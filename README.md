# Eos — Part A: Observing Planner

> **Just want to run the site?** Follow [SETUP.md](SETUP.md). The home page gives a quick Go / Maybe / Stay in verdict without AI; the AI planner described below is at `/planner`.

*Plan your night under the stars, from dusk until dawn.* Named after Eos, the Greek goddess of dawn.

Ask a question like *"What can I see tonight from Flagstaff with binoculars?"* and get an observing plan based on real sky positions and a live cloud forecast.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then add your API key
```

## Run it, one layer at a time

1. **Test the astronomy alone (no LLM, no API key):**
   `python -m astro_copilot.visibility`
   The first run downloads `de421.bsp` (~17 MB), the planetary ephemeris Skyfield uses.

2. **See the graph structure:**
   `python -m astro_copilot.main --graph` and paste the output into https://mermaid.live

3. **Run the full agent:**
   `python -m astro_copilot.main "What can I see tonight from Flagstaff with binoculars?"`

4. **Open the website:**
   `python -m astro_copilot.server`, then go to http://127.0.0.1:8000 in your browser.
   Press Ctrl+C in the terminal to stop it.

On the website you can fill in a form (place suggestions as you type, night, equipment, object)
or switch to "Ask in your own words". The form skips the AI's question-reading step, so it's faster.

**Finding a place.** Type a town or village. If several share a name, add the district or state
after a comma: `Manora, Nainital`. If it isn't in the list (Open-Meteo's list misses some villages,
like Jibhi in Himachal), click **"Search OpenStreetMap"** at the bottom of the suggestions. In a typed
question, pick **"None of these: search OpenStreetMap"**. For a spot no map database knows (a hilltop, a field, a small
hamlet), paste its coordinates instead: in Google Maps, right-click the spot and click the numbers
to copy them (e.g. `29.3617, 79.6850`). You can put a name in front (`Beluwakhan 29.3617, 79.6850`),
and degrees-minutes-seconds or a full Google Maps link work too. Coordinates also work in a typed
question: *"What can I see tonight from 29.3617, 79.685?"*

You'll see each node print as it runs. Try a cloudy place to watch the weather loop skip ahead to the next night.

## Observing notes (RAG)

Before writing the plan, the app looks up notes in a small library: how to find each object,
what it looks like with your equipment, Wikipedia descriptions, and tips for tonight's conditions
(haze, city skies, a bright Moon). The notes are Markdown files in `knowledge/`; edit or add your own.

One-time setup (and again after editing the notes):

```
ollama pull nomic-embed-text
python -m astro_copilot.build_knowledge
```

Try a search: `python -m astro_copilot.build_knowledge --search "how do I find the hercules cluster"`

Without this step the app still works, just without the extra notes.

## Light pollution (optional, no API key needed)

The app adjusts its suggestions for how bright your sky is (the Bortle scale, 1 = pristine, 9 = inner city).
For an accurate value it reads the World Atlas of artificial sky brightness (Falchi et al. 2016) offline,
using the free `bortlefinder` package (needs Python 3.11+). One-time setup:

```
pip install "bortlefinder[build]"
bortlefinder-fetch-grid
```

The second command downloads the atlas once (about 684 MB) and keeps a small 19 MB grid on your computer.
The atlas data is licensed CC BY-NC 4.0 (non-commercial use only).

Without it, the app guesses from the town's population. On the website you can also pick the sky
darkness yourself, or press "Use my location" to plan for exactly where you are.

## Project layout

| File | Role |
|---|---|
| `catalog.py` | 15 bright Messier objects (replace with OpenNGC later) |
| `visibility.py` | Skyfield: altitude, direction, darkness, moon, per object |
| `knowledge.py` | RAG: searches the notes library (embeddings + Chroma) |
| `build_knowledge.py` | RAG: builds the library from `knowledge/` and Wikipedia |
| `darkness.py` | Light pollution: satellite map lookup, Bortle class, population guess |
| `weather.py` | Open-Meteo geocoding + cloud cover (free, no key), live air quality (WAQI, optional) |
| `coords.py` | Reads pasted coordinates and Google Maps links into an exact spot |
| `osm.py` | Second place search on OpenStreetMap (on request only, 1 per second, cached) |
| `llm.py` | Swappable LLM via `init_chat_model` |
| `graph.py` | The LangGraph state, nodes, routing, and loop |
| `main.py` | CLI that streams node-by-node progress |
| `server.py` | FastAPI web server: runs the graph and streams progress to the page |
| `web/` | The website: `index.html`, `style.css`, `app.js` |

## Where the LLM is (and isn't) used

The LLM only does two things: turning messy language into structured data (`parse_request`) and turning structured data back into friendly language (`write_plan`). Everything in between is deterministic code, so the astronomy is never hallucinated.

## Next steps

- ~~Step 2 — RAG~~ ✅ done (see "Observing notes" above)
- **Step 3 — Bigger catalog:** load OpenNGC and filter by magnitude.
- **Step 4 — Planets:** add the Moon, Jupiter, Saturn, etc. from the same ephemeris.
- **Then Part B:** CLIP image search, so each target comes with a picture.
