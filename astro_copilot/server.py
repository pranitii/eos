"""Web server for Eos.

Run from the project folder (the one that contains the `web` folder):
    python -m astro_copilot.server
then open http://127.0.0.1:8000 in your browser.

How it works:
- The browser sends your question to POST /api/plan.
- This server runs the same LangGraph agent as the command-line version.
- While the graph runs, the server sends back one line of JSON per step
  ("NDJSON"), so the page can show progress live.
- If the graph pauses to ask "which Springfield?", the server sends a
  "question" line and stops. The browser shows a dropdown, then sends the
  answer back with the same thread_id, and the graph carries on.
"""
import json
import uuid
from datetime import date
from pathlib import Path
from typing import Literal
from zoneinfo import available_timezones

from dotenv import load_dotenv

load_dotenv()  # read MODEL from .env before the graph is built

import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException, Query  # noqa: E402
from fastapi.responses import FileResponse, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from langgraph.types import Command  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from .accounts import router as account_router  # noqa: E402
from .catalog import CATALOG  # noqa: E402
from .coords import parse_coordinates  # noqa: E402
from .google_login import router as google_router  # noqa: E402
from .graph import build_graph  # noqa: E402
from .osm import search_places as osm_search  # noqa: E402
from .tonight import ForecastError, tonight  # noqa: E402
from .places import search as search_places  # noqa: E402
from .weather import timezone_at  # noqa: E402

WEB_DIR = Path(__file__).resolve().parent.parent / "web"  # where index.html lives

# Friendly names for each graph step, shown on the page
STEP_LABELS = {
    "parse_request": "Read your question",
    "locate": "Found the place on the map",
    "check_sky_darkness": "Checked light pollution",
    "check_weather": "Checked the cloud forecast",
    "next_night": "Too cloudy, trying the next night",
    "compute_visibility": "Worked out what's up in the sky",
    "lookup_target": "Looked up your object",
    "rank_targets": "Picked the best targets",
    "retrieve_notes": "Looked up observing notes",
    "write_plan": "Wrote your observing plan",
    "all_cloudy": "Cloudy every night",
    "report_error": "Hit a problem",
}

app = FastAPI(title="Eos")
planner = build_graph()  # built once, shared by every request


class PlaceIn(BaseModel):
    """A place the user picked from the suggestions (straight from /api/places)."""
    name: str
    lat: float
    lon: float
    timezone: str
    population: int | None = None


class PlanRequest(BaseModel):
    """What the browser sends: a typed question ("ask"), the filled-in form ("form"),
    or an answer to a "which place?" pause (thread_id + choice)."""
    mode: Literal["ask", "form"] = "ask"
    # Form fields (mode "form")
    place: PlaceIn | None = None
    night: str | None = None   # YYYY-MM-DD
    equipment: Literal["naked_eye", "binoculars", "telescope"] | None = None
    target: str | None = None  # a catalog ID like "M31", or None for "best targets"
    # Typed question (mode "ask")
    query: str | None = None
    thread_id: str | None = None
    choice: int | None = None
    lat: float | None = None   # set when the user pressed "Use my location"
    lon: float | None = None
    sky: str = "auto"          # sky darkness: auto, city, suburbs, village or dark


def _line(**data) -> str:
    """One JSON object on one line: the format the browser reads."""
    return json.dumps(data, default=float) + "\n"


def _run(graph_input, thread_id: str):
    """Run (or resume) the graph and yield progress lines as they happen."""
    config = {"configurable": {"thread_id": thread_id}}
    try:
        # Two kinds of messages come out of the graph:
        #   "updates": a step finished (as before)
        #   "custom":  a piece of the plan, sent by write_plan while the AI is writing
        for mode, step in planner.stream(graph_input, config, stream_mode=["updates", "custom"]):
            if mode == "custom":
                yield _line(type="plan_chunk", text=step["plan_chunk"])
                continue
            for node, update in step.items():
                if node == "__interrupt__":  # the graph paused to ask something
                    yield _line(type="question", thread_id=thread_id, **update[0].value)
                    return
                label = STEP_LABELS.get(node, node)
                if node == "retrieve_notes":
                    status = update.get("notes_status")
                    label += {"ok": f" ({len(update.get('notes', []))} found)",
                              "not_built": " (library not built yet)",
                              "error": " (couldn't search the library)"}.get(status, "")
                if node == "check_sky_darkness":
                    d = update.get("sky_darkness")
                    label += f" (Bortle {d['bortle']}, {d['label'].lower()})" if d else " (unknown)"
                if node == "check_weather":
                    bits = []
                    if update.get("cloud_cover") is not None:
                        bits.append(f"{update['cloud_cover']:.0f}% cloud")
                    if update.get("haze"):
                        bits.append(update["haze"]["rating"])
                    if bits:
                        label += f" ({', '.join(bits)})"
                yield _line(type="step", node=node, label=label)
    except Exception as exc:  # e.g. Ollama not running
        yield _line(type="done", status="error", plan=f"Something went wrong: {exc}")
        return

    # The graph finished: send everything the page needs to draw the results
    state = planner.get_state(config).values
    sky = state.get("sky") or {}
    if state.get("error"):
        status = "error"
    elif not sky:
        status = "cloudy"  # all_cloudy ends without computing the sky
    else:
        status = "ok"
    yield _line(
        type="done",
        status=status,
        plan=state.get("plan", ""),
        location=(state.get("location") or {}).get("name"),
        night=state.get("night"),
        nights_skipped=max(state.get("nights_tried", 1) - 1, 0),
        cloud_cover=state.get("cloud_cover"),
        target_not_found=state.get("target_not_found"),
        haze=state.get("haze"),
        sky_darkness=state.get("sky_darkness"),
        notes=state.get("notes", []),
        equipment=state.get("equipment"),
        target=state.get("target"),
        dark_window=sky.get("dark_window"),
        moon=sky.get("moon"),
        targets=state.get("targets", []),
    )


@app.post("/api/plan")
def plan(req: PlanRequest):
    if req.thread_id and req.choice is not None:
        # Answer to "which place?": resume the paused graph
        lines = _run(Command(resume=req.choice), req.thread_id)
    else:
        # A brand-new question gets a brand-new thread
        coords = None
        if req.lat is not None and req.lon is not None:
            coords = {"lat": round(req.lat, 4), "lon": round(req.lon, 4)}  # ~10 m is plenty
        graph_input = {"user_coords": coords, "sky_choice": req.sky}

        if req.mode == "form":
            # Everything is already filled in, so the graph skips the AI's
            # "read the question" step (see route_start in graph.py).
            try:
                night = date.fromisoformat(req.night or "").isoformat()
            except ValueError:
                return StreamingResponse(_problem("Please pick a night."),
                                         media_type="application/x-ndjson")
            if req.equipment is None:
                return StreamingResponse(_problem("Please pick your equipment."),
                                         media_type="application/x-ndjson")
            graph_input.update(query="", night=night, equipment=req.equipment,
                               target=req.target or None, nights_tried=0)
            if req.place and not coords:
                graph_input["location"] = req.place.model_dump()
        else:
            graph_input["query"] = (req.query or "").strip()

        lines = _run(graph_input, uuid.uuid4().hex)
    return StreamingResponse(lines, media_type="application/x-ndjson")


def _problem(message: str):
    """A one-line reply in the same format as a real run, so the page shows it nicely."""
    yield _line(type="done", status="error", plan=message)


@app.get("/api/places")
def places(q: str = Query(min_length=2, max_length=2000)):  # Google Maps links are long
    """Place suggestions while the user types, e.g. q=Spri -> Springfield, Illinois, ...

    If the text is coordinates (or a Google Maps link), the one suggestion is that
    exact spot, for places no database has a name for.
    """
    spot = parse_coordinates(q)
    if spot:
        tz = timezone_at(spot.lat, spot.lon)
        if tz is None:
            return []  # couldn't reach the weather service for the time zone
        return [{"name": spot.name(), "lat": spot.lat, "lon": spot.lon,
                 "timezone": tz, "population": None, "exact_spot": True}]
    try:
        return search_places(q)  # the list scrolls, so 20 fit comfortably
    except Exception:
        return []  # no internet or the service is down: just show no suggestions


@app.get("/api/places/osm")
def places_osm(q: str = Query(min_length=2, max_length=200)):
    """A second search, on OpenStreetMap, for places Open-Meteo doesn't know (e.g. Jibhi).

    Only called when the user clicks "Search OpenStreetMap", never on every key
    press: that's one of the rules of OpenStreetMap's free search service.
    """
    return osm_search(q)


@app.get("/api/catalog")
def catalog():
    """Every object the app knows, for the "Object" dropdown."""
    return [{"id": o.id, "name": o.name, "kind": o.kind, "magnitude": o.magnitude}
            for o in CATALOG]


app.include_router(account_router)
app.include_router(google_router)


class TonightRequest(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    timezone: str | None = None
    population: int | None = None
    equipment: Literal["naked_eye", "binoculars", "telescope"] = "naked_eye"
    until: int = Field(default=12, ge=3, le=12)  # hours after 18:00 you can stay out


@app.post("/api/tonight")
def tonight_verdict(req: TonightRequest):
    """The quick verdict for 7 nights (no AI, so it only takes a few seconds)."""
    if req.timezone and req.timezone not in available_timezones():
        raise HTTPException(422, "Unknown time zone")
    try:
        return tonight(req.lat, req.lon, req.timezone, req.population, req.equipment, req.until)
    except ForecastError:
        raise HTTPException(503, "The weather service can't be reached right now.")


@app.get("/api/find")
def find(q: str = Query(min_length=2, max_length=2000)):
    """Like /api/places, but a failed search is an error instead of an empty list,
    so the page can say "try again" rather than "no such place"."""
    spot = parse_coordinates(q)
    if spot:
        return places(q) or _search_down()
    for attempt in range(2):
        try:
            return search_places(q)
        except Exception:
            if attempt:
                _search_down()


def _search_down():
    raise HTTPException(503, "Place search can't be reached right now.")


@app.get("/")
def home():
    return FileResponse(WEB_DIR / "home.html")


@app.get("/sw.js")
def service_worker():
    return FileResponse(WEB_DIR / "sw.js", media_type="text/javascript")


@app.get("/planner")
def planner_page():
    return FileResponse(WEB_DIR / "index.html")


# Serves style.css and app.js at /static/style.css and /static/app.js
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def main() -> None:
    print("Eos is running at http://127.0.0.1:8000  (press Ctrl+C to stop)")
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
