"""Build the knowledge library (the "R" in RAG). Run once, and again after editing notes:

    python -m astro_copilot.build_knowledge

Then try a search to see what it finds:

    python -m astro_copilot.build_knowledge --search "how do I find the hercules cluster"

Steps:
  1. LOAD     the Markdown notes in knowledge/objects and knowledge/tips
  2. FETCH    a short description of each catalog object from Wikipedia
              (saved in knowledge/wikipedia/ so later builds work offline)
  3. SPLIT    everything into small chunks, each labelled with what it's about
  4. EMBED    each chunk into numbers with the embedding model (Ollama)
  5. STORE    the chunks and their numbers in Chroma (knowledge_db/)
"""
import argparse
import json
import shutil
import time

import requests
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from .catalog import CATALOG
from .knowledge import COLLECTION, DB_DIR, KNOWLEDGE_DIR, get_embeddings, library_ready, search

WIKI_DIR = KNOWLEDGE_DIR / "wikipedia"
WIKI_SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
# Wikipedia asks automated tools to say who they are
HEADERS = {"User-Agent": "Eos-stargazing/0.1 (personal learning project)"}
NOTES_SOURCE = "Eos observing notes"


# ---------- 1. Load our own notes ----------

def load_notes() -> list[Document]:
    """Split each note at its headings, so "Finding it" and "What you'll see"
    become separate chunks, each remembering which object and topic it's about."""
    by_heading = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "title"), ("##", "topic")], strip_headers=True)
    docs = []
    for path in sorted((KNOWLEDGE_DIR / "objects").glob("*.md")):
        for chunk in by_heading.split_text(path.read_text(encoding="utf-8")):
            chunk.metadata.update(kind="object", object_id=path.stem, source=NOTES_SOURCE, url="")
            docs.append(chunk)
    for path in sorted((KNOWLEDGE_DIR / "tips").glob("*.md")):
        for chunk in by_heading.split_text(path.read_text(encoding="utf-8")):
            chunk.metadata.update(kind="tip", object_id="", topic=chunk.metadata.get("title", ""),
                                  source=NOTES_SOURCE, url="")
            docs.append(chunk)
    return docs


# ---------- 2. Wikipedia descriptions ----------

def _wiki_title(obj) -> str:
    if obj.id.startswith("NGC"):
        return f"NGC_{obj.id[3:]}"
    return f"Messier_{obj.id[1:]}" if obj.id[1:].isdigit() else obj.name.replace(" ", "_")


def load_wikipedia(refresh: bool = False) -> list[Document]:
    """A short Wikipedia summary for each catalog object, e.g. "Messier 13"."""
    WIKI_DIR.mkdir(exist_ok=True)
    docs = []
    for obj in CATALOG:
        cache = WIKI_DIR / f"{obj.id}.json"
        if refresh or not cache.exists():
            summary = _fetch_summary(_wiki_title(obj))
            if summary:
                cache.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        if cache.exists():
            s = json.loads(cache.read_text(encoding="utf-8"))
            docs.append(Document(
                page_content=s["extract"],
                metadata={"kind": "object", "object_id": obj.id, "topic": "About it",
                          "title": f"{obj.id} · {obj.name}",
                          "source": f"Wikipedia: {s['title']} (CC BY-SA 4.0)", "url": s["url"]}))
    return docs


def _fetch_summary(title: str) -> dict | None:
    try:
        # Wikipedia says "slow down" (429) if we ask too fast, so wait a moment and retry.
        for attempt in range(4):
            resp = requests.get(WIKI_SUMMARY_URL.format(title=title), headers=HEADERS, timeout=15)
            if resp.status_code not in (429, 500, 502, 503, 504) or attempt == 3:
                break
            time.sleep(2 * (attempt + 1))
        resp.raise_for_status()
        data = resp.json()
        return {"title": data["title"], "extract": data["extract"],
                "url": data["content_urls"]["desktop"]["page"]}
    except (requests.RequestException, KeyError, ValueError) as exc:
        print(f"  (couldn't fetch Wikipedia page {title}: {type(exc).__name__}. Skipping it.)")
        return None


# ---------- 3-5. Split, embed and store ----------

def split(docs: list[Document]) -> list[Document]:
    """Cut anything long into ~700-character pieces that overlap a little,
    so a sentence cut in half still appears whole in one of the pieces."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=700, chunk_overlap=80)
    return splitter.split_documents(docs)


def build(refresh_wikipedia: bool = False, embeddings=None) -> int:
    from langchain_chroma import Chroma

    print("1. Loading notes...")
    notes = load_notes()
    print(f"   {len(notes)} sections from knowledge/objects and knowledge/tips")
    print("2. Wikipedia descriptions...")
    wiki = load_wikipedia(refresh_wikipedia)
    print(f"   {len(wiki)} of {len(CATALOG)} objects")
    print("3. Splitting into chunks...")
    chunks = split(notes + wiki)
    print(f"   {len(chunks)} chunks")

    print("4-5. Embedding and storing (this can take a minute)...")
    if DB_DIR.exists():
        shutil.rmtree(DB_DIR)  # start fresh, so edited or deleted notes don't linger
    Chroma.from_documents(chunks, embeddings or get_embeddings(),
                          collection_name=COLLECTION, persist_directory=str(DB_DIR))
    print(f"Done: {len(chunks)} chunks saved in {DB_DIR}")
    return len(chunks)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or search the knowledge library.")
    parser.add_argument("--search", metavar="TEXT", help="search the library instead of building it")
    parser.add_argument("--refresh-wikipedia", action="store_true",
                        help="download the Wikipedia descriptions again")
    args = parser.parse_args()

    if args.search:
        if not library_ready():
            print("The library isn't built yet. Run:  python -m astro_copilot.build_knowledge")
            return
        try:
            hits = search(args.search, k=4)
        except Exception as exc:
            print(f"Search failed ({type(exc).__name__}). Is Ollama running, and did you run "
                  f"'ollama pull nomic-embed-text'?")
            return
        for i, hit in enumerate(hits, start=1):
            label = hit.get("object_id") or "tip"
            print(f"\n{i}. [{label} · {hit.get('topic', '')}]  ({hit['source']})\n{hit['text']}")
        return
    try:
        build(refresh_wikipedia=args.refresh_wikipedia)
    except Exception as exc:
        print(f"\nBuild failed: {type(exc).__name__}: {exc}\n"
              "Is Ollama running, and did you run 'ollama pull nomic-embed-text'?")


if __name__ == "__main__":
    main()
