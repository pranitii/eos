"""The LangGraph workflow for the observing planner.

Flow (run `python -m astro_copilot.main --graph` for a diagram):

    START --typed question--> parse_request --> locate
          --website form----------------------> locate
                                                  |  (may pause: "which Springfield?")
                                                  v
                                          check_sky_darkness   (light pollution)
                                                  v
    next_night  <--cloudy--  check_weather  (clouds + haze; tries up to 3 nights)
        |__________________________^    |
                                        |--still cloudy--> all_cloudy
                                        |--clear, no object named--> compute_visibility -> rank_targets --.
                                        |--clear, object named-----> lookup_target ------------------------+
                                                                                                          v
                                                                    retrieve_notes (RAG) --> write_plan
Any problem along the way goes to report_error instead.
"""
import json
import re
from datetime import date, datetime, timedelta
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from .catalog import SHOWPIECES, find_object, needed_limit
from .coords import parse_coordinates
from .osm import search_places as osm_search
from .places import search as search_places
from . import knowledge
from .darkness import NAKED_EYE_LIMIT, sky_darkness
from .llm import get_llm
from .visibility import PLANETS, compute_night
from .weather import (combine_haze, live_air_quality, night_cloud_cover, night_haze,
                      timezone_at)

CLEAR_THRESHOLD = 40.0  # max average cloud cover (%) we accept
MAX_NIGHTS = 3          # how many nights to try before giving up

# Rough faintest magnitude you can see with each setup under a rural sky (Bortle 4).
# Light pollution and haze make these numbers smaller (see faintest_visible).
LIMITING_MAG = {"naked_eye": 6.0, "binoculars": 9.0, "telescope": 11.5}
DIFFUSE_KINDS = {"galaxy", "nebula", "planetary nebula", "supernova remnant"}


# ---------- State: the shared "notebook" every node reads from and writes to ----------

class PlannerState(TypedDict, total=False):
    query: str
    user_coords: dict | None   # {"lat": .., "lon": ..} if the user shared their location
    sky_choice: str            # "auto", or the user's pick: city / suburbs / village / dark
    sky_darkness: dict | None  # light pollution: bortle, label, sqm, source
    place: str
    location: dict
    night: str            # YYYY-MM-DD
    equipment: str
    target: str | None    # a specific object the user asked about, if any
    target_not_found: str | None  # they asked for this, but it isn't in the catalog
    cloud_cover: float | None
    haze: dict | None     # smoke/dust forecast: aerosol_optical_depth, pm2_5, rating
    nights_tried: int
    sky: dict
    targets: list[dict]
    notes: list[dict]     # RAG: notes looked up for the targets and tonight's conditions
    notes_status: str     # "ok", "not_built" (run build_knowledge first) or "error"
    plan: str
    error: str


class ObservingRequest(BaseModel):
    """Schema the LLM must fill in when reading the user's question."""
    place: str = Field(default="", description="The town or village name, e.g. 'Flagstaff'. "
                       "If the user also names a district, state or country, add it after a "
                       "comma, e.g. 'Manora, Nainital' or 'Springfield, Illinois'. "
                       "Empty string if the user names no place.")
    night: str = Field(description="Date of the observing night, YYYY-MM-DD")
    equipment: Literal["naked_eye", "binoculars", "telescope"] = Field(
        description="Use naked_eye if the user doesn't mention equipment")
    target: str | None = Field(
        default=None,
        description="One specific object the user asks about. Write ONLY its catalog ID "
                    "or name, e.g. 'M45' or 'Pleiades', with no extra words or brackets. "
                    "Leave it null (empty) when the user asks in general what is visible, "
                    "e.g. 'what can I see tonight' or 'what is visible from Delhi'. "
                    "Never invent a placeholder such as 'visible_objects' or 'all'.")


# Words a small model sometimes puts in `target` instead of leaving it empty.
NOT_A_TARGET = {"", "none", "null", "na", "nil", "nothing", "anything", "everything", "all",
                "objects", "sky", "stars", "tonight", "general", "any", "unknown"}


def clean_target(raw: str | None) -> str | None:
    """Turn fake targets like 'visible_objects', 'None' or 'all' into a real None."""
    if not raw:
        return None
    squashed = re.sub(r"[^a-z0-9]", "", raw.lower())  # 'visible_objects' -> 'visibleobjects'
    if squashed in NOT_A_TARGET or "visible" in squashed or squashed.startswith("whatcan"):
        return None
    return raw.strip()


# Words that don't name one particular object, so they don't count as "mentioned".
VAGUE_WORDS = {"the", "a", "an", "and", "of", "in", "m", "messier", "galaxy", "galaxies",
               "nebula", "nebulae", "nebulas", "cluster", "clusters", "star", "stars",
               "planet", "planets", "constellation", "constellations", "bright", "moon"}


def target_from_question(target: str | None, question: str) -> str | None:
    """Keep the AI's target only if the user's question really mentions it.

    Small models sometimes invent one for a general question, e.g. "what can I see
    tonight?" -> target "Jupiter". We check the AI's answer against the user's own words.
    """
    target = clean_target(target)
    if target is None:
        return None
    if find_object(question):          # the question itself names a catalog object
        return target
    asked = re.sub(r"[^a-z0-9]", "", question.lower())
    words = [w for w in re.findall(r"[a-z0-9]+", target.lower()) if w not in VAGUE_WORDS]
    return target if any(w in asked for w in words) else None


# ---------- Nodes: each takes the state and returns the fields it updates ----------

def parse_request(state: PlannerState) -> dict:
    llm = get_llm(temperature=0).with_structured_output(ObservingRequest)
    try:
        req = llm.invoke([
            SystemMessage(f"Extract observing details. Today is {date.today().isoformat()}. "
                          "'Tonight' means today's date."),
            HumanMessage(state["query"]),
        ])
    except Exception as exc:
        print("AI couldn't read the question:", type(exc).__name__, str(exc)[:200])
        return {"error": "The AI that reads questions isn't available right now. Use “Plan with the form” "
                         "instead (it works without AI), or run `python -m astro_copilot.check` to see what's missing."}
    wanted = _planet_in(state["query"])
    update = {"place": req.place, "night": req.night, "equipment": req.equipment,
              "target": wanted or target_from_question(req.target, state["query"]), "nights_tried": 0}
    # Coordinates in the question ("from 29.36, 79.68") are read by code, not the AI,
    # so the numbers can't get garbled. They beat any place name the AI picked out.
    spot = parse_coordinates(state["query"])
    if spot and not state.get("user_coords"):
        update["user_coords"] = {"lat": spot.lat, "lon": spot.lon, "label": spot.pretty()}
    return update


def _planet_in(text: str) -> str | None:
    """'Can I see Saturn tonight?' -> 'Saturn'. "Full Moon"-style mentions count too."""
    return next((name for _, name, *_ in PLANETS if re.search(rf"\b{name}\b", text or "", re.I)), None)


def locate(state: PlannerState) -> dict:
    if state.get("error"):
        return {}
    if state.get("location"):
        return {}  # the website form already picked an exact place from the suggestions

    # The user shared their location from the browser, or typed coordinates in
    # their question: use that exact spot directly.
    coords = state.get("user_coords")
    if coords:
        tz = timezone_at(coords["lat"], coords["lon"])
        if tz is None:
            return {"error": "I couldn't look up the time zone for that spot. Try again?"}
        name = coords.get("label") or \
            f"Your location ({abs(coords['lat']):.2f}°{'N' if coords['lat'] >= 0 else 'S'}, " \
            f"{abs(coords['lon']):.2f}°{'E' if coords['lon'] >= 0 else 'W'})"
        return {"location": {"name": name, "lat": coords["lat"], "lon": coords["lon"],
                             "timezone": tz, "population": None}}

    if not state.get("place"):
        return {"error": "Tell me a town or city, or press “Use my location”."}
    try:
        matches = search_places(state["place"], 5)
    except Exception as exc:
        return {"error": f"Geocoding failed: {exc}"}
    from_osm = False
    if not matches:
        # Not in Open-Meteo's list: try OpenStreetMap (e.g. Jibhi). The user asked
        # a question, so this one search is allowed. Repeat runs come from its cache.
        matches, from_osm = osm_search(state["place"], count=5), True
    if not matches:
        return {"error": f"I couldn't find a place called '{state['place']}'. "
                         "Try adding the district, or paste its coordinates from Google Maps."}
    if len(matches) == 1:
        return {"location": matches[0]}

    # Several places share this name: pause the graph and ask the user.
    # interrupt() stops here and hands the question to main.py. When main.py
    # resumes the graph, this node runs again from the top, and this time
    # interrupt() returns the user's answer (the number they picked).
    options = [m["name"] for m in matches]
    if not from_osm:  # the right one may be missing (e.g. Jibhi): offer the second search
        options.append("None of these: search OpenStreetMap")
    choice = interrupt({
        "question": f"I found several places called '{state['place']}'. Which one?",
        "options": options,
    })
    if choice < len(matches):
        return {"location": matches[choice]}

    more = osm_search(state["place"], count=5)
    if not more:
        return {"error": f"OpenStreetMap doesn't know '{state['place']}' either. "
                         "Paste its coordinates from Google Maps instead."}
    if len(more) == 1:
        return {"location": more[0]}
    # A second pause, for OpenStreetMap's matches (interrupts are matched in order)
    choice = interrupt({
        "question": f"OpenStreetMap found these places called '{state['place']}'. Which one?",
        "options": [m["name"] for m in more],
    })
    return {"location": more[choice]}


def check_sky_darkness(state: PlannerState) -> dict:
    """How much light pollution there is here (done once, not every night)."""
    loc = state["location"]
    darkness = sky_darkness(loc["lat"], loc["lon"], population=loc.get("population"),
                            choice=state.get("sky_choice") or "auto")
    return {"sky_darkness": darkness}


def check_weather(state: PlannerState) -> dict:
    loc = state["location"]
    night = date.fromisoformat(state["night"])
    cover = night_cloud_cover(loc["lat"], loc["lon"], loc["timezone"], night)
    # Smoke and haze don't make us skip the night (crop-burning smoke can last
    # for weeks), but they change what's worth looking at.
    forecast = night_haze(loc["lat"], loc["lon"], loc["timezone"], night)
    # A live station reading only tells us about the air right now, so we use it
    # for tonight only. (It catches things forecasts miss, like Diwali fireworks.)
    live = live_air_quality(loc["lat"], loc["lon"]) if _is_tonight(night, loc["timezone"]) else None
    return {"cloud_cover": cover, "haze": combine_haze(forecast, live),
            "nights_tried": state.get("nights_tried", 0) + 1}


def _is_tonight(night: date, tz_name: str) -> bool:
    """Is `night` the night happening now? (Before 6 am, it's still last night.)"""
    now = datetime.now(ZoneInfo(tz_name))
    return night == (now - timedelta(hours=6)).date()


def faintest_visible(state: PlannerState) -> float:
    """The faintest magnitude you can see tonight with your equipment.

    Starts from the equipment's limit under a rural sky, then:
    - Light pollution: a brighter sky hides fainter stars. We shift the limit by
      how much the naked-eye limit here differs from a rural sky (Bortle 4 = 6.0).
      E.g. a city (Bortle 8, naked-eye limit 4.0) takes away 2 magnitudes.
    - Haze: each 1.0 of aerosol optical depth dims starlight by about 1.1
      magnitudes straight overhead, and a typical object (~40° up) shines
      through about 1.5x that much air, so we take away 1.6 per 1.0 of AOD.
      We use the "effective" AOD, which also counts ground-level smoke (PM2.5).
    """
    limit = LIMITING_MAG[state["equipment"]]
    darkness = state.get("sky_darkness")
    if darkness:
        limit += NAKED_EYE_LIMIT[darkness["bortle"]] - NAKED_EYE_LIMIT[4]
    limit -= 1.6 * _haze_amount(state)
    return round(limit, 1)


def _haze_amount(state: PlannerState) -> float:
    """Tonight's haze as one number (effective AOD): 0 = crisp, 1+ = very smoky."""
    haze = state.get("haze") or {}
    return haze.get("effective_aod") or haze.get("aerosol_optical_depth") or 0.0


def next_night(state: PlannerState) -> dict:
    return {"night": (date.fromisoformat(state["night"]) + timedelta(days=1)).isoformat()}


def compute_visibility(state: PlannerState) -> dict:
    loc = state["location"]
    sky = compute_night(loc["lat"], loc["lon"], date.fromisoformat(state["night"]), loc["timezone"])
    return {"sky": sky}


def rank_targets(state: PlannerState) -> dict:
    sky = state["sky"]
    limit = faintest_visible(state)  # equipment limit, made brighter by haze
    moon = sky.get("moon") or {"illumination": 0, "fraction_of_dark_time_up": 0}
    moon_glare = moon["illumination"] * moon["fraction_of_dark_time_up"]
    haze_glow = min(_haze_amount(state), 1.0)  # 0 = crisp sky, 1 = very smoky
    bortle = (state.get("sky_darkness") or {}).get("bortle", 4)
    city_glow = max(bortle - 4, 0) / 5  # 0 under a rural sky, 1 in an inner city

    scored = []
    for obj in sky["objects"]:
        if needed_limit(obj["kind"], obj["magnitude"]) > limit:
            continue  # too faint for this equipment (or tonight's haze)
        score = obj["peak_altitude_deg"] / 90 + (limit - obj["magnitude"]) / max(limit, 1.0)
        if obj["kind"] in DIFFUSE_KINDS:
            score -= 0.5 * moon_glare  # moonlight washes out faint fuzzy objects
            score -= 0.5 * haze_glow   # so does smoke: it scatters city light back down
            score -= 0.6 * city_glow   # and so does a light-polluted sky
        if obj["kind"] in ("moon", "planet"):
            score = min(score, 2.0) + 0.2  # easy to find, but they mustn't crowd everything out
        if obj["id"] in SHOWPIECES:
            score += 0.4
        if obj["kind"] in ("star", "double star"):
            score -= 1.0  # easy but plain: only suggested when little else shows
        scored.append({**obj, "score": round(score, 2)})

    scored.sort(key=lambda o: o["score"], reverse=True)
    solar = [o for o in scored if o["kind"] in ("moon", "planet")][:3]  # leave room for the stars
    return {"targets": [o for o in scored if o["kind"] not in ("moon", "planet") or o in solar][:6]}


def lookup_target(state: PlannerState) -> dict:
    """Used instead of compute_visibility + rank_targets when the user names one object."""
    obj = find_object(state["target"])
    loc = state["location"]
    planet = [p for p in PLANETS if p[1].lower() == state["target"].strip().lower()]
    if planet:
        sky = compute_night(loc["lat"], loc["lon"], date.fromisoformat(state["night"]), loc["timezone"],
                            objects=[], planets=planet)
        return {"sky": sky, "targets": sky["objects"]}
    if obj is None:
        # Not in our catalog (e.g. the Sombrero Galaxy). Instead of stopping with
        # an error, say so and fall back to the normal "best tonight" list.
        sky = compute_night(loc["lat"], loc["lon"], date.fromisoformat(state["night"]),
                            loc["timezone"])
        ranked = rank_targets({**state, "sky": sky})["targets"]
        return {"sky": sky, "targets": ranked, "target_not_found": state["target"]}
    sky = compute_night(loc["lat"], loc["lon"], date.fromisoformat(state["night"]),
                        loc["timezone"], objects=[obj])
    # If the object never gets above MIN_ALT while it's dark, this list is empty
    limit = faintest_visible(state)
    targets = [{**t, "too_faint_tonight": needed_limit(t["kind"], t["magnitude"]) > limit} for t in sky["objects"]]
    return {"sky": sky, "targets": targets}


EQUIPMENT_WORDS = {"naked_eye": "the naked eye", "binoculars": "binoculars", "telescope": "a telescope"}


def retrieve_notes(state: PlannerState) -> dict:
    """RAG step: look up notes in the knowledge library before writing the plan.

    For each target: how to find it and what it looks like (only notes about
    that object). Plus general tips that match tonight's conditions, e.g. haze,
    a city sky or a bright Moon. If the library isn't built yet, the plan is
    still written, just without the extra notes.
    """
    if not knowledge.library_ready():
        return {"notes": [], "notes_status": "not_built"}

    equipment = EQUIPMENT_WORDS[state["equipment"]]
    targets = state.get("targets", [])
    per_target = 3 if len(targets) == 1 else 1  # more detail when there's only one object
    notes = []
    try:
        for t in targets:
            notes += knowledge.search(
                f"How to find {t['name']} ({t['id']}) and what it looks like with {equipment}",
                k=per_target, where={"object_id": t["id"]})
        notes += knowledge.search(f"Observing tips for {_conditions(state)}, using {equipment}",
                                  k=2, where={"kind": "tip"})
    except Exception:  # e.g. the embedding model isn't downloaded, or Ollama isn't running
        return {"notes": [], "notes_status": "error"}

    unique = list({(n["object_id"], n["topic"], n["text"]): n for n in notes}.values())
    return {"notes": unique, "notes_status": "ok"}


def _conditions(state: PlannerState) -> str:
    """Tonight's conditions in words, to find matching tips."""
    words = []
    haze = state.get("haze") or {}
    if haze.get("rating") in ("hazy", "very hazy", "smoky"):
        words.append("hazy, smoky skies")
    if (state.get("sky_darkness") or {}).get("bortle", 0) >= 6:
        words.append("a light-polluted city sky")
    moon = (state.get("sky") or {}).get("moon") or {}
    if moon.get("illumination", 0) * moon.get("fraction_of_dark_time_up", 0) > 0.3:
        words.append("a bright Moon")
    return " and ".join(words) or "a beginner seeing faint objects under dark skies"


COMPASS_WORDS = {"N": "north", "NE": "north-east", "E": "east", "SE": "south-east",
                 "S": "south", "SW": "south-west", "W": "west", "NW": "north-west"}


def facts_text(state: PlannerState) -> str:
    """Everything that is a fact (times, directions, Moon, smog), written by code.

    Small AI models get numbers wrong, so they never write these.
    """
    from .tonight import _looks  # here, because tonight.py imports this file

    lines, sky = [], state["sky"]
    if state.get("target_not_found"):
        lines.append(f"**{state['target_not_found']}** isn't in the catalog yet, so here are the best targets instead.")
    if state.get("nights_tried", 1) > 1:
        lines.append(f"Earlier nights look cloudy, so this plan is for **{state['night']}**.")
    haze, dark = state.get("haze") or {}, state.get("sky_darkness") or {}
    if haze.get("rating") in ("very hazy", "smoky"):
        lines.append("Tonight is a **poor night** because of heavy smog. Only bright things are worth trying.")
    elif haze.get("rating") == "hazy":
        lines.append("There's some haze, so stick to bright things.")
    if state.get("cloud_cover") is None:
        lines.append("The cloud forecast isn't available, so check the sky before you go.")
    if dark.get("bortle", 0) >= 6:
        lines.append("Town lights hide the faintest things here.")
    moon = sky.get("moon")
    if moon and moon.get("up"):
        lines.append(f"**Moon:** {round(moon['illumination'] * 100)}% lit, {moon['up']}.")
    if sky.get("dark_window"):
        lines.append(f"**Dark hours:** {sky['dark_window'][0]} to {sky['dark_window'][1]}.")
    else:
        lines.append("It doesn't get dark enough that night.")
    text = "\n\n".join(lines) + "\n\n### What to look at\n\n"
    targets = sorted(state["targets"], key=lambda t: (t["peak_time"] < "12:00", t["peak_time"]))
    for t in targets:
        where = ("almost straight up" if t["peak_altitude_deg"] >= 75 else
                 f"face {COMPASS_WORDS[t['direction_at_peak']]}, about "
                 f"{max(1, round(t['peak_altitude_deg'] / 10))} fists above the horizon")
        text += (f"- **{t['name']}** at {t['peak_time']}: {where}. "
                 + ("Too faint to see tonight because of haze or city lights.\n" if t.get("too_faint_tonight")
                    else _looks(t["id"], t["kind"], t["magnitude"], state["equipment"]) + "\n"))
    return text + ("" if targets else "Nothing is well placed and bright enough that night.\n")


# The AI may only talk about how to look. Sentences with numbers, times or Moon claims are dropped.
_UNSAFE = re.compile(r"\d|\bmoon|\brises?\b|\bsets?\b|o'clock|midnight|degrees?|clouds?|percent"
                     r"|\b(north|south|east|west)|\b(start|begin) with\b|\bfirst\b|high in the sky|pick a night|choose a time", re.I)


def write_plan(state: PlannerState) -> dict:
    send = get_stream_writer()  # the website shows each piece as soon as it's sent
    facts = facts_text(state)
    send({"plan_chunk": facts})
    plan = [facts]
    if not any(not t.get("too_faint_tonight") for t in state["targets"]):
        return {"plan": facts}

    def emit(piece: str) -> None:
        plan.append(piece)
        send({"plan_chunk": piece})

    # Short notes keep the prompt well inside the small model's memory, so it's quick
    notes = [f"- {n['object_id'] or 'General tip'}: {n['text'][:260]}" for n in state.get("notes", [])][:6]
    names = ", ".join(f"{t['name']} ({t['id']})" for t in state["targets"][:4])
    messages = [
        SystemMessage("You help beginners look at the night sky. Write 4 short, friendly sentences of advice on "
                      "how to find and enjoy the targets, using only the notes. Plain words, no lists, no headings. "
                      "Don't mention numbers, times, dates, the Moon, weather or where things are in the sky tonight."),
        HumanMessage(f"Targets: {names}\nUsing: {EQUIPMENT_WORDS[state['equipment']]}\nNotes:\n"
                     + ("\n".join(notes) or "- (none: give general advice about letting your eyes adjust)")),
    ]
    try:
        started, buffer = False, ""
        for chunk in get_llm(max_words=110).stream(messages):
            buffer += _chunk_text(chunk)
            *done, buffer = re.split(r"(?<=[.!?])\s+", buffer)
            for sentence in done:
                if not _UNSAFE.search(sentence):
                    emit(("" if started else "\n### Tips from the AI guide\n\n") + sentence.strip() + " ")
                    started = True
        if buffer.strip().endswith((".", "!", "?")) and not _UNSAFE.search(buffer):
            emit(("" if started else "\n### Tips from the AI guide\n\n") + buffer.strip())
    except Exception as exc:  # Ollama isn't running, the model isn't downloaded, a bad key...
        print("AI tips skipped:", type(exc).__name__, str(exc)[:200])
        emit("\n*The AI guide isn't available right now, so this plan has no extra tips.*")
    return {"plan": "".join(plan)}


def _chunk_text(chunk) -> str:
    """The text inside one streamed piece. Most models send a string; some send
    a list of blocks like [{"type": "text", "text": "..."}]."""
    if isinstance(chunk.content, str):
        return chunk.content
    return "".join(b.get("text", "") for b in chunk.content if isinstance(b, dict))


def all_cloudy(state: PlannerState) -> dict:
    return {"plan": f"Sorry, the forecast for {state['location']['name']} looks cloudy for the "
                    f"next {MAX_NIGHTS} nights. Try again in a few days!"}


def report_error(state: PlannerState) -> dict:
    return {"plan": state["error"]}


# ---------- Routing: functions that decide which edge to follow ----------

def route_start(state: PlannerState) -> str:
    """The website form sends night and equipment already filled in, so the AI
    doesn't need to read a question. A typed question goes through parse_request."""
    return "locate" if state.get("equipment") else "parse_request"


def route_after_locate(state: PlannerState) -> str:
    return "report_error" if state.get("error") else "check_sky_darkness"


def route_after_weather(state: PlannerState) -> str:
    cover = state.get("cloud_cover")
    if cover is None or cover <= CLEAR_THRESHOLD:
        # clear, or unknown (plan anyway and say so)
        return "lookup_target" if state.get("target") else "compute_visibility"
    if state["nights_tried"] < MAX_NIGHTS:
        return "next_night"
    return "all_cloudy"


def route_after_lookup(state: PlannerState) -> str:
    return "report_error" if state.get("error") else "retrieve_notes"


# ---------- Wiring it all together ----------

def build_graph():
    g = StateGraph(PlannerState)
    for name, fn in [
        ("parse_request", parse_request), ("locate", locate),
        ("check_sky_darkness", check_sky_darkness),
        ("check_weather", check_weather), ("next_night", next_night),
        ("compute_visibility", compute_visibility), ("rank_targets", rank_targets),
        ("lookup_target", lookup_target),
        ("retrieve_notes", retrieve_notes),
        ("write_plan", write_plan), ("all_cloudy", all_cloudy),
        ("report_error", report_error),
    ]:
        g.add_node(name, fn)

    g.add_conditional_edges(START, route_start, ["parse_request", "locate"])
    g.add_edge("parse_request", "locate")
    g.add_conditional_edges("locate", route_after_locate, ["report_error", "check_sky_darkness"])
    g.add_edge("check_sky_darkness", "check_weather")
    g.add_conditional_edges("check_weather", route_after_weather,
                            ["compute_visibility", "lookup_target", "next_night", "all_cloudy"])
    g.add_conditional_edges("lookup_target", route_after_lookup, ["report_error", "retrieve_notes"])
    g.add_edge("next_night", "check_weather")  # the loop
    g.add_edge("compute_visibility", "rank_targets")
    g.add_edge("rank_targets", "retrieve_notes")
    g.add_edge("retrieve_notes", "write_plan")  # RAG: look things up, then write
    for terminal in ("write_plan", "all_cloudy", "report_error"):
        g.add_edge(terminal, END)
    # The checkpointer saves the notebook while the graph is paused,
    # so it can carry on from the same spot after the user answers.
    return g.compile(checkpointer=InMemorySaver())
