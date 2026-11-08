"""The knowledge library for RAG (Retrieval-Augmented Generation).

The library is a folder of notes (knowledge/), turned into a vector database
(knowledge_db/) by build_knowledge.py. Here we SEARCH it by meaning:

    "how do I find the Hercules cluster?"
        -> embedding (a list of ~768 numbers that captures the meaning)
        -> the stored chunks whose numbers are closest
        -> "Find the 'Keystone', the four-star trapezoid at the centre of Hercules..."

The search works on meaning, not exact words: "it's smoky tonight" finds the
note titled "Observing through haze and smoke".
"""
import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "knowledge"     # the notes, as Markdown files you can read and edit
DB_DIR = ROOT / "knowledge_db"         # the vector database built from them
COLLECTION = "night_sky_notes"


def get_embeddings():
    """The model that turns text into embeddings. Runs locally on Ollama.

    nomic-embed-text was trained to expect a short label in front of the text:
    "search_document: " for notes we store and "search_query: " for questions.
    Adding them makes searches noticeably more accurate.
    """
    from langchain_core.embeddings import Embeddings
    from langchain_ollama import OllamaEmbeddings

    model = os.getenv("EMBED_MODEL", "nomic-embed-text")
    inner = OllamaEmbeddings(model=model)
    if not model.startswith("nomic-embed"):
        return inner

    class NomicEmbeddings(Embeddings):
        def embed_documents(self, texts):
            return inner.embed_documents([f"search_document: {t}" for t in texts])

        def embed_query(self, text):
            return inner.embed_query(f"search_query: {text}")

    return NomicEmbeddings()


@lru_cache
def get_store():
    """The Chroma vector database on disk (opened once, then reused)."""
    from langchain_chroma import Chroma
    return Chroma(collection_name=COLLECTION, embedding_function=get_embeddings(),
                  persist_directory=str(DB_DIR))


def library_ready() -> bool:
    """True once build_knowledge.py has been run."""
    return DB_DIR.is_dir() and any(DB_DIR.iterdir())


def search(query: str, k: int = 2, where: dict | None = None) -> list[dict]:
    """The k chunks closest in meaning to `query`.

    `where` filters by label first, e.g. {"object_id": "M13"} searches only the
    notes about M13, and {"kind": "tip"} only the general observing tips.
    """
    docs = get_store().similarity_search(query, k=k, filter=where)
    return [{"text": d.page_content, **d.metadata} for d in docs]
