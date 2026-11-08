# Night Sky Copilot: The Code, Explained

This guide walks through every file in the project, a few lines at a time.

**Read the files in this order.** Each one builds on the one before:

1. `catalog.py`: the list of objects (easiest)
2. `weather.py`: talking to websites
3. `visibility.py`: the astronomy math
4. `llm.py`: connecting to the AI
5. `graph.py`: the "brain" that ties it all together
6. `main.py`: the button you press to start it

Open each file next to this guide in VS Code or Notepad and follow along.

---

## A few Python basics you'll see everywhere

| You see | It means |
|---|---|
| `# some text` | A **comment**. Python ignores it; it's a note for humans. |
| `"""some text"""` | A **docstring**: a longer note explaining what a file or function does. |
| `import x` / `from x import y` | Borrow code from another file or library. |
| `def name(...):` | Define a **function**: a reusable mini-program. |
| `return x` | The function hands `x` back to whoever called it. |
| `x: float` | A **type hint**: "x should be a decimal number". Python doesn't enforce it; it's a note. |
| `-> dict` | Type hint for what the function returns. |
| `{"a": 1, "b": 2}` | A **dictionary**: labels (keys) paired with values. Like a contact card. |
| `[1, 2, 3]` | A **list**: items in order. |
| `None` | "Nothing" / "no value". |
| `f"Hello {name}"` | An **f-string**: text with variables slotted in. |

---

## 1. `catalog.py`: the list of sky objects

```python
"""A small starter catalog of bright deep-sky objects (J2000 coordinates). ..."""
```
A note saying what this file is. "J2000" means the coordinates are measured as of the year 2000. Stars drift very slowly, so astronomers pick a fixed reference date.

```python
from dataclasses import dataclass
```
Borrows `dataclass`, a shortcut for making a "template" for data.

```python
@dataclass(frozen=True)
class SkyObject:
```
Creates a template called `SkyObject`. Think of it like a blank trading card that every object fills in.
- `@dataclass` (a "decorator", the `@` thing) writes the boring setup code for us.
- `frozen=True` means that once a card is made, it can't be changed. That way nothing accidentally edits Andromeda's position.

```python
    id: str           # e.g. "M31"
    name: str         # e.g. "Andromeda Galaxy"
    kind: str         # galaxy, nebula, open cluster, ...
    ra_deg: float     # right ascension in degrees
    dec_deg: float    # declination in degrees
    magnitude: float  # lower = brighter
```
The fields on the card:
- **RA (right ascension)** and **Dec (declination)** are the sky's version of longitude and latitude. Every object has a fixed "address" on the sky.
- **Magnitude** is brightness, and it works *backwards*: 1 is very bright, 6 is the faintest your eyes can see, and 9 needs binoculars.

```python
CATALOG: list[SkyObject] = [
    SkyObject("M31", "Andromeda Galaxy", "galaxy", 10.68, 41.27, 3.4),
    ...
]
```
A list of 15 filled-in cards. "M" numbers come from the Messier catalog, a famous list of bright objects from the 1700s. Each line fills in the fields in the same order as above.

---

## 2. `weather.py`: asking websites for map and weather info

```python
from datetime import date, datetime, time, timedelta
import requests
```
- `date`, `datetime`, `time`, `timedelta` are tools for dates and times. A `timedelta` is a length of time, like "8 hours".
- `requests` is a library for downloading things from websites.

```python
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
```
Two web addresses we'll ask questions to. The ALL_CAPS names are a Python habit meaning "this is a setting that never changes."

### `geocode(place)`: turn a city name into a map position

```python
def geocode(place: str) -> dict | None:
```
Takes a place name and returns a dictionary, or `None` if the place isn't found. (`|` means "or".)

```python
    resp = requests.get(GEOCODE_URL, params={"name": place, "count": 1}, timeout=10)
```
Sends a request to the website, like typing
`geocoding-api.open-meteo.com/v1/search?name=Flagstaff&count=1` into a browser.
- `count: 1` means "just give me the best match."
- `timeout=10` means "give up if it takes more than 10 seconds."

```python
    resp.raise_for_status()
```
If the website replied with an error (like "404 not found"), stop here and raise an error instead of carrying on with garbage.

```python
    results = resp.json().get("results") or []
```
- `.json()` turns the website's text reply into a Python dictionary.
- `.get("results")` grabs the "results" part, or `None` if it's missing.
- `or []` means "if that's empty or None, use an empty list instead." It's a safety net.

```python
    if not results:
        return None
```
If nothing matched, return `None`, meaning "I couldn't find it."

```python
    top = results[0]
```
Take the first (best) result. Lists start counting at 0, not 1.

```python
    return {
        "name": ", ".join(p for p in (top.get("name"), top.get("country")) if p),
        "lat": top["latitude"],
        "lon": top["longitude"],
        "timezone": top.get("timezone", "UTC"),
    }
```
Builds our own neat dictionary from the website's answer:
- `"name"` glues the city and country together with `", "`, giving "Flagstaff, United States". The `if p` skips any part that's missing.
- `lat`/`lon` are the latitude and longitude.
- `timezone` is something like `"America/Phoenix"`. `.get(..., "UTC")` means "use UTC if it's missing."

### `night_cloud_cover(...)`: how cloudy will the night be?

```python
def night_cloud_cover(lat, lon, tz_name, night) -> float | None:
```
Returns the average cloud cover as a percentage (0 = clear, 100 = totally cloudy), or `None` if we couldn't find out.

```python
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "cloud_cover",
        "timezone": tz_name,
        "forecast_days": 8,
    }
```
What we ask the weather site for: hour-by-hour cloud cover for the next 8 days, with times in the *local* time zone. Without the time zone, "20:00" would mean 8 pm in London, not in Flagstaff.

```python
    try:
        resp = requests.get(FORECAST_URL, params=params, timeout=10)
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
    except (requests.RequestException, KeyError):
        return None
```
`try` / `except` means: "Try this. If one of these errors happens, don't crash; do this instead."
- `RequestException` covers any internet problem (no Wi-Fi, site down, timeout).
- `KeyError` means the reply didn't have an `"hourly"` section.
- Either way we return `None` ("weather unknown") instead of crashing the whole app.

`hourly` now looks roughly like this:
```python
{"time": ["2026-10-31T00:00", "2026-10-31T01:00", ...],
 "cloud_cover": [85, 90, ...]}
```
Two lists that line up: the 1st time goes with the 1st cloud number, and so on.

```python
    start = datetime.combine(night, time(20, 0))
    end = start + timedelta(hours=8)
```
The window we care about runs from 8 pm on the chosen night until 8 hours later (4 am).

```python
    values = [
        cover for stamp, cover in zip(hourly["time"], hourly["cloud_cover"])
        if cover is not None and start <= datetime.fromisoformat(stamp) <= end
    ]
```
This is a **list comprehension**, a compact way to build a list. In plain English:
> "Walk through the times and cloud numbers side by side (`zip` pairs them up). Keep each cloud number if it isn't missing **and** its time is between 8 pm and 4 am."

`datetime.fromisoformat(stamp)` turns the text `"2026-10-31T20:00"` into a real date-time we can compare.

```python
    return round(sum(values) / len(values), 1) if values else None
```
Average = total ÷ how many, rounded to 1 decimal place. If the list is empty (the night is too far in the future), return `None`.

---

## 3. `visibility.py`: the astronomy math

This is the most "sciency" file. The big idea:
> For one night, check the sky every 30 minutes. At each check, work out where the Sun, the Moon and every object are. Keep the objects that get high enough while it's dark.

```python
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import numpy as np
from skyfield import almanac
from skyfield.api import Star, load, wgs84

from .catalog import CATALOG, SkyObject
```
- `lru_cache` makes a function remember its answer (more on that below).
- `ZoneInfo` handles time zones (it needs the `tzdata` package on Windows).
- `numpy` (nicknamed `np`) does math on whole lists of numbers at once. It's fast.
- `skyfield` is the astronomy library. `Star` is a fixed point in the sky, `load` downloads data files, and `wgs84` describes Earth's shape so we can place you on it.
- The last line pulls in our 15 objects from `catalog.py`.

```python
DARK_SUN_ALT = -12.0
MIN_ALT = 20.0
STEP_MINUTES = 30
```
Settings you can tweak:
- **-12°**: when the Sun is 12° below the horizon, the sky is dark enough to see most things. (-18° is fully dark.)
- **20°**: objects lower than 20° above the horizon are hidden by haze, buildings and trees.
- **30**: check the sky every 30 minutes.

### `_ephemeris()`: load the planet data once

```python
@lru_cache
def _ephemeris():
    return load.timescale(), load("de421.bsp")
```
- An **ephemeris** is a table of where the Sun, Moon and planets are at any moment. `de421.bsp` is NASA JPL's version (17 MB). `load` downloads it the first time and reuses the saved file after that.
- `load.timescale()` is Skyfield's clock. It handles leap seconds and other time details.
- `@lru_cache` means the first call does the work and every later call reuses the answer. Without it we'd re-open the 17 MB file every time.
- The `_` at the start of the name is a Python habit meaning "private helper, only used inside this file."

### `_compass(az_deg)`: turn an angle into N / NE / E ...

```python
def _compass(az_deg: float) -> str:
    points = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return points[int((az_deg + 22.5) // 45) % 8]
```
**Azimuth** is the compass angle: 0° = North, 90° = East, 180° = South, 270° = West.
- There are 8 directions, so each one covers 45°.
- `+ 22.5` shifts things so that "N" covers 337.5° to 22.5° (centered on 0°) instead of 0° to 45°.
- `// 45` is whole-number division. It says which 45° slice you're in (0 to 8).
- `% 8` (remainder after dividing by 8) wraps 8 back around to 0, so 350° comes out as "N".

Example: 100° → (100 + 22.5) // 45 = 2 → `points[2]` = "E". ✅

### `_night_samples(night, tz_name)`: the list of check times

```python
def _night_samples(night: date, tz_name: str) -> list[datetime]:
    start = datetime(night.year, night.month, night.day, 18, 0, tzinfo=ZoneInfo(tz_name))
    count = (12 * 60) // STEP_MINUTES + 1
    return [start + timedelta(minutes=i * STEP_MINUTES) for i in range(count)]
```
- `start` is 6 pm (18:00) local time on the chosen night.
- `count` is 12 hours × 60 minutes ÷ 30 = 24 steps, plus 1 to include 6 am itself, so **25 check times**.
- The list comes out as 18:00, 18:30, 19:00, … 06:00. (`range(count)` counts 0, 1, 2 … 24.)

### `compute_night(...)`: the main calculation

```python
def compute_night(lat, lon, night, tz_name, objects=CATALOG) -> dict:
```
Inputs: where you are, which night, your time zone, and the objects to check (the 15 from the catalog unless you pass a different list).

```python
    ts, eph = _ephemeris()
    samples = _night_samples(night, tz_name)
    t = ts.from_datetimes(samples)
```
- Get the clock (`ts`) and planet data (`eph`).
- Make the 25 check times.
- Turn them into one Skyfield `Time` object that holds all 25 times at once. This is what makes the math fast: we calculate all 25 moments in one go instead of looping.

```python
    observer = eph["earth"] + wgs84.latlon(lat, lon)
    obs_at = observer.at(t)
```
- `observer` means "you, standing at this spot on Earth." It's Earth's center plus your position on the surface.
- `obs_at` is where you are in space at each of the 25 times. Earth is spinning and orbiting, so it's different each time.

```python
    sun_alt = obs_at.observe(eph["sun"]).apparent().altaz()[0].degrees
```
This chain reads left to right:
1. `.observe(eph["sun"])`: where the Sun looks from your spot, allowing for the ~8 minutes its light takes to reach us
2. `.apparent()`: adds small real-world corrections (like how Earth's motion slightly shifts where things appear)
3. `.altaz()`: converts to **altitude** (height above the horizon) and **azimuth** (compass direction), and gives back three things: altitude, azimuth, distance
4. `[0]`: take the first one, the altitude
5. `.degrees`: as numbers in degrees

The result is a list of 25 Sun heights, one for each check time.

```python
    dark = sun_alt < DARK_SUN_ALT
```
Compares all 25 at once and gives a list of `True`/`False` values: `True` where the Sun is below -12° (dark), `False` where it isn't. numpy lets you compare a whole list in one line.

```python
    if not dark.any():
        return {"dark_window": None, "moon": None, "objects": []}
```
If it's *never* dark (e.g. summer in northern Norway, where the Sun barely sets), return an empty result.

```python
    dark_idx = np.flatnonzero(dark)
    mid = int(dark_idx[len(dark_idx) // 2])
```
- `flatnonzero` gives the **positions** of the `True` values. For example, `[3, 4, 5, ..., 20]` means samples 3 to 20 are dark.
- `mid` is the position in the middle of the dark period. We use it to check the Moon's phase at the middle of the night.

```python
    moon_alt = obs_at.observe(eph["moon"]).apparent().altaz()[0].degrees
    moon = {
        "illumination": round(float(almanac.fraction_illuminated(eph, "moon", t[mid])), 2),
        "fraction_of_dark_time_up": round(float(np.mean(moon_alt[dark] > 0)), 2),
    }
```
- `moon_alt` is the Moon's height at all 25 times (same recipe as the Sun).
- `illumination` is how much of the Moon is lit: 0 = new moon (great for stargazing), 1 = full moon (very bright, washes out faint things).
- `fraction_of_dark_time_up` takes only the dark times (`moon_alt[dark]`), asks "is the Moon above the horizon?" (`> 0`) and averages the answers. `True` counts as 1 and `False` as 0, so the average works out to the fraction of time the Moon is up. 0.5 means it's up for half the dark hours.

```python
    visible = []
    for obj in objects:
```
Start an empty list, then go through the 15 objects one at a time.

```python
        star = Star(ra_hours=obj.ra_deg / 15.0, dec_degrees=obj.dec_deg)
```
Turn the object's sky address into something Skyfield understands. Skyfield wants RA in *hours*, not degrees. The sky has 360° and RA goes from 0 to 24 hours, so 1 hour = 15°, which is why we divide by 15.

```python
        alt, az, _ = obs_at.observe(star).apparent().altaz()
```
Same recipe as the Sun, but this time we keep altitude **and** azimuth. The `_` means "I don't need the third thing (distance), throw it away."

```python
        alt_dark = np.where(dark, alt.degrees, -90.0)
```
`np.where(condition, A, B)` means "where the condition is True use A, otherwise use B." So during dark times we keep the real height, and during twilight we pretend the object is at -90° (straight down). That way a twilight time can never "win" as the best time.

```python
        best = int(np.argmax(alt_dark))
        peak = float(alt_dark[best])
```
- `argmax` finds the **position** of the biggest number, i.e. the time when the object is highest.
- `peak` is that height.

```python
        if peak < MIN_ALT:
            continue
```
If it never gets above 20° in the dark, skip it. `continue` jumps straight to the next object in the loop.

```python
        visible.append({
            "id": obj.id,
            "name": obj.name,
            "kind": obj.kind,
            "magnitude": obj.magnitude,
            "peak_altitude_deg": round(peak, 1),
            "peak_time": samples[best].strftime("%H:%M"),
            "direction_at_peak": _compass(float(az.degrees[best])),
            "hours_above_min_alt": float(np.sum(alt_dark >= MIN_ALT)) * STEP_MINUTES / 60,
        })
```
Add a summary card for this object to the `visible` list:
- `peak_time`: the clock time it's highest. `strftime("%H:%M")` formats it like "22:30".
- `direction_at_peak`: the compass direction to face at that time.
- `hours_above_min_alt`: count how many check times it's above 20° (`np.sum` on True/False counts the Trues), multiply by 30 minutes, then divide by 60 to get hours.

```python
    return {
        "dark_window": (samples[dark_idx[0]].strftime("%H:%M"),
                        samples[dark_idx[-1]].strftime("%H:%M")),
        "moon": moon,
        "objects": visible,
    }
```
The final answer for the night:
- `dark_window`: when darkness starts (first dark sample) and ends (last dark sample; `[-1]` means "the last item").
- The moon info, and the list of visible objects.

```python
if __name__ == "__main__":
    import json
    result = compute_night(35.20, -111.65, date.today(), "America/Phoenix")
    print(json.dumps(result, indent=2, default=float))
```
`if __name__ == "__main__":` means "only run this when the file is started directly" (with `python -m astro_copilot.visibility`), not when another file imports it. It's a built-in test using Flagstaff tonight. `json.dumps(..., indent=2)` prints the result neatly, and `default=float` handles numbers that JSON doesn't know how to print.

---

## 4. `llm.py`: plugging in the AI

```python
import os
from langchain.chat_models import init_chat_model
```
- `os` lets Python read your computer's settings ("environment variables"). That's where the `.env` values end up.
- `init_chat_model` is LangChain's universal adapter: one function that can connect to Claude, ChatGPT, Ollama and more.

```python
def get_llm(temperature: float = 0.3):
    return init_chat_model(os.getenv("MODEL", "anthropic:claude-haiku-5-5"),
                           temperature=temperature)
```
- `os.getenv("MODEL", ...)` reads the `MODEL` setting. If it's missing, it falls back to Claude Haiku. **That's why you got the Anthropic error earlier**: your `.env` still said `anthropic:...`.
- The format is `"company:model"`, e.g. `"ollama:qwen2.5"`.
- **Temperature** is creativity. 0 means "always give the same, most likely answer" (good for filling in forms), and higher values are more varied (good for writing). 0.3 is a little creative.

Because every other file calls `get_llm()`, switching AI only means changing one line in `.env`.

---

## 5. `graph.py`: the brain (LangGraph)

LangGraph lets you draw your program as a **flowchart**:
- **Nodes** are boxes, each one doing a single job.
- **Edges** are arrows saying which box comes next.
- **State** is a shared notebook that gets passed from box to box. Each box reads what it needs and writes down its results.

```
parse_request → locate → check_weather ──clear──→ compute_visibility → rank_targets → write_plan
                             ↑    │
                             │    ├─cloudy──→ next_night ─┐
                             └────┼───────────────────────┘
                                  └─still cloudy after 3 nights──→ all_cloudy
```

### Imports and settings

```python
import json
from datetime import date, timedelta
from typing import Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from .llm import get_llm
from .visibility import compute_night
from .weather import geocode, night_cloud_cover
```
- `json` turns Python data into text that we hand to the AI.
- `Literal` and `TypedDict` describe the shape of data (more below).
- `SystemMessage` and `HumanMessage` are the two kinds of chat messages: **system** is the instructions for the AI ("you are a guide…"), and **human** is what the user said.
- `StateGraph`, `START` and `END` are the flowchart builder plus its start and finish points.
- `pydantic` builds strict forms the AI must fill in.
- The last three lines pull in our own files.

```python
CLEAR_THRESHOLD = 40.0
MAX_NIGHTS = 3
LIMITING_MAG = {"naked_eye": 6.0, "binoculars": 9.0, "telescope": 11.5}
DIFFUSE_KINDS = {"galaxy", "nebula", "planetary nebula", "supernova remnant"}
```
- Up to 40% cloud counts as "clear enough."
- Try at most 3 nights.
- `LIMITING_MAG` is the faintest magnitude each kind of equipment can show. Remember that a bigger number means fainter.
- `DIFFUSE_KINDS` are faint, fuzzy objects that moonlight washes out easily. Star clusters are sharp points, so they handle moonlight better. (`{...}` without colons is a **set**: a bag of unique items, good for "is X in here?" checks.)

### The State (the shared notebook)

```python
class PlannerState(TypedDict, total=False):
    query: str
    place: str
    location: dict
    night: str
    equipment: str
    cloud_cover: float | None
    nights_tried: int
    sky: dict
    targets: list[dict]
    plan: str
    error: str
```
A list of every page in the notebook. `total=False` means the pages can be blank to start with. At the start only `query` is filled in, and each node fills in more as the program runs.

### The form the AI must fill in

```python
class ObservingRequest(BaseModel):
    place: str = Field(description="Only the city or town name, e.g. 'Flagstaff'. ...")
    night: str = Field(description="Date of the observing night, YYYY-MM-DD")
    equipment: Literal["naked_eye", "binoculars", "telescope"] = Field(
        description="Use naked_eye if the user doesn't mention equipment")
```
A strict form with 3 boxes. The `description`s are instructions the AI actually reads.
`Literal[...]` means the AI **must** pick exactly one of these three words, so it can't invent "big telescope." This is how we turn messy English into clean data.

### Node 1: `parse_request` (AI reads the question)

```python
def parse_request(state: PlannerState) -> dict:
    llm = get_llm(temperature=0).with_structured_output(ObservingRequest)
```
Get the AI with temperature 0 (no creativity, we want accuracy) and tell it: "your answer **must** be a filled-in `ObservingRequest` form."

```python
    try:
        req = llm.invoke([
            SystemMessage(f"Extract observing details. Today is {date.today().isoformat()}. "
                          "'Tonight' means today's date."),
            HumanMessage(state["query"]),
        ])
```
`invoke` sends the messages and waits for the reply. We tell the AI today's date because AI models don't know what day it is, so "tonight" would mean nothing to them otherwise.

```python
    except Exception as exc:
        return {"error": f"Couldn't understand the request: {exc}"}
```
If anything goes wrong (wrong API key, Ollama not running, AI filled in the form badly), don't crash; write the error into the notebook. **That's the message you saw with the 401 error.**

```python
    return {"place": req.place, "night": req.night, "equipment": req.equipment, "nights_tried": 0}
```
**Important idea:** a node returns *only the pages it changed*. LangGraph copies them into the notebook for you.

### Node 2: `locate` (find it on the map)

```python
def locate(state: PlannerState) -> dict:
    if state.get("error"):
        return {}
```
If the previous step already failed, do nothing (`{}` = change nothing). There's always an arrow from parse_request to locate, so locate has to check for this itself.

```python
    try:
        location = geocode(state["place"])
    except Exception as exc:
        return {"error": f"Geocoding failed: {exc}"}
    if location is None:
        return {"error": f"I couldn't find a place called '{state['place']}'."}
    return {"location": location}
```
Call `geocode` from `weather.py`. If the internet fails or the place doesn't exist, record an error. Otherwise save the location.

### Node 3: `check_weather`

```python
def check_weather(state: PlannerState) -> dict:
    loc = state["location"]
    cover = night_cloud_cover(loc["lat"], loc["lon"], loc["timezone"],
                              date.fromisoformat(state["night"]))
    return {"cloud_cover": cover, "nights_tried": state.get("nights_tried", 0) + 1}
```
Get the cloud cover for the current night and add 1 to the "nights tried" counter. `date.fromisoformat` turns the text `"2026-10-31"` into a real date.

### Node 4: `next_night`

```python
def next_night(state: PlannerState) -> dict:
    return {"night": (date.fromisoformat(state["night"]) + timedelta(days=1)).isoformat()}
```
Move the date forward one day, then turn it back into text. That's all it does. The loop happens because of the arrows, not inside this function.

### Node 5: `compute_visibility`

```python
def compute_visibility(state: PlannerState) -> dict:
    loc = state["location"]
    sky = compute_night(loc["lat"], loc["lon"], date.fromisoformat(state["night"]), loc["timezone"])
    return {"sky": sky}
```
Hands the work to `visibility.py` and saves the result under `sky`.

### Node 6: `rank_targets` (pick the best objects)

```python
def rank_targets(state: PlannerState) -> dict:
    sky = state["sky"]
    limit = LIMITING_MAG[state["equipment"]]
    moon = sky.get("moon") or {"illumination": 0, "fraction_of_dark_time_up": 0}
    moon_glare = moon["illumination"] * moon["fraction_of_dark_time_up"]
```
- `limit` is how faint your equipment can go (binoculars → 9.0).
- `moon_glare` combines how bright the Moon is with how long it's up. A full moon up all night gives 1 × 1 = 1 (worst case), and a new moon gives 0 (best case).

```python
    scored = []
    for obj in sky["objects"]:
        if obj["magnitude"] > limit:
            continue
```
Skip anything too faint for your equipment.

```python
        score = obj["peak_altitude_deg"] / 90 + (limit - obj["magnitude"]) / limit
```
The **score** has two parts, each roughly between 0 and 1:
- **Height**: altitude ÷ 90. Straight overhead (90°) scores 1.
- **Brightness**: how much brighter it is than your limit. For example, the Pleiades (mag 1.6) with binoculars (limit 9) gives (9 − 1.6) ÷ 9 ≈ 0.82.

```python
        if obj["kind"] in DIFFUSE_KINDS:
            score -= 0.5 * moon_glare
```
Fuzzy objects lose up to 0.5 points when the Moon is bright.

```python
        scored.append({**obj, "score": round(score, 2)})
```
`{**obj, "score": ...}` means "copy everything from `obj` and add a `score` field."

```python
    scored.sort(key=lambda o: o["score"], reverse=True)
    return {"targets": scored[:6]}
```
- Sort by score, highest first. `lambda o: o["score"]` is a tiny one-line function meaning "sort using each item's score."
- `[:6]` keeps only the top 6.

These scoring rules are made up by us. They're sensible guesses, and you can change the numbers to see what happens.

### Node 7: `write_plan` (AI writes the answer)

```python
def write_plan(state: PlannerState) -> dict:
    facts = {
        "location": state["location"]["name"],
        "night": state["night"],
        "nights_skipped_for_clouds": state["nights_tried"] - 1,
        "average_cloud_cover_percent": state.get("cloud_cover"),
        "equipment": state["equipment"],
        "dark_window": state["sky"]["dark_window"],
        "moon": state["sky"]["moon"],
        "targets": state["targets"],
    }
```
Collect all the facts the AI needs into one dictionary. `nights_tried - 1` is how many cloudy nights we skipped (if we got it on the first try, that's 1 − 1 = 0).

```python
    response = get_llm().invoke([
        SystemMessage("You are a friendly observing guide. Write a concise observing plan "
                      "using ONLY the data provided. ..."),
        HumanMessage(json.dumps(facts, indent=2)),
    ])
    return {"plan": response.content}
```
- The system message gives the AI its rules. "Using ONLY the data provided" is the key one: it tells the AI not to make up facts.
- `json.dumps` turns the facts into text the AI can read.
- `response.content` is the text the AI wrote. We save it as `plan`.

The comment at the top of this function marks where **RAG (Stage A2)** will go: we'll look up real descriptions of each object and add them to `facts`.

### Nodes 8 and 9: the "sad endings"

```python
def all_cloudy(state):
    return {"plan": f"Sorry, the forecast for ... looks cloudy for the next {MAX_NIGHTS} nights. ..."}

def report_error(state):
    return {"plan": state["error"]}
```
Two simple endings. Neither uses the AI; they just write a message as the plan.

### Routing: the "if this, go there" signs

```python
def route_after_locate(state) -> str:
    return "report_error" if state.get("error") else "check_weather"
```
After `locate`: if there's an error, go to `report_error`, otherwise go to `check_weather`. The function returns the **name** of the next node.

```python
def route_after_weather(state) -> str:
    cover = state.get("cloud_cover")
    if cover is None or cover <= CLEAR_THRESHOLD:
        return "compute_visibility"
    if state["nights_tried"] < MAX_NIGHTS:
        return "next_night"
    return "all_cloudy"
```
After `check_weather`:
1. If the weather is unknown or clear enough, go ahead and plan. (If it's unknown, the plan will say the forecast wasn't available.)
2. If it's cloudy and we've tried fewer than 3 nights, try the next night.
3. Otherwise, give up nicely.

In your run, the counter went 1 (100% cloud) → 2 (86%) → 3 (13%, clear!) → plan.

### Building the flowchart

```python
def build_graph():
    g = StateGraph(PlannerState)
```
Start an empty flowchart that uses our notebook layout.

```python
    for name, fn in [("parse_request", parse_request), ("locate", locate), ...]:
        g.add_node(name, fn)
```
Add every box, giving each one a name and the function it runs.

```python
    g.add_edge(START, "parse_request")
    g.add_edge("parse_request", "locate")
```
Fixed arrows: always go this way.

```python
    g.add_conditional_edges("locate", route_after_locate, ["report_error", "check_weather"])
    g.add_conditional_edges("check_weather", route_after_weather,
                            ["compute_visibility", "next_night", "all_cloudy"])
```
"Choice" arrows. After `locate`, ask `route_after_locate` where to go. The list says which boxes it *could* pick, so LangGraph can draw the diagram.

```python
    g.add_edge("next_night", "check_weather")  # the loop
```
**This one line makes the loop.** After moving to the next night, go back and check the weather again.

```python
    g.add_edge("compute_visibility", "rank_targets")
    g.add_edge("rank_targets", "write_plan")
    for terminal in ("write_plan", "all_cloudy", "report_error"):
        g.add_edge(terminal, END)
    return g.compile()
```
The rest of the arrows. All three endings lead to `END`. `compile()` checks the flowchart for mistakes and turns it into a runnable app.

---

## 6. `main.py`: the start button

```python
import sys
from dotenv import load_dotenv

load_dotenv()

from .graph import build_graph  # noqa: E402
```
- `sys` gives access to what you typed in the terminal.
- `load_dotenv()` reads your `.env` file and turns each line into a setting that `os.getenv` can see.
- **The order matters:** we load `.env` *before* importing `graph`, so the settings are ready in time. Normally imports go at the top of a file, so `# noqa: E402` tells code-checking tools "yes, I know, this is on purpose."

```python
def main() -> None:
    app = build_graph()
```
Build the flowchart.

```python
    if "--graph" in sys.argv:
        print(app.get_graph().draw_mermaid())
        return
```
`sys.argv` is the list of words you typed after `python -m astro_copilot.main`. If one of them is `--graph`, print the flowchart as Mermaid code (a text format for diagrams; paste it into mermaid.live) and stop.

```python
    query = " ".join(sys.argv[1:]) or "What can I see tonight from Flagstaff with binoculars?"
    print(f"Question: {query}\n")
```
- `sys.argv[1:]` is everything you typed after the program name. `" ".join` glues the words back into one sentence.
- If you typed nothing, use the default question.
- `\n` adds a blank line.

```python
    plan = None
    for step in app.stream({"query": query}, stream_mode="updates"):
```
- `app.stream(...)` runs the flowchart, starting with a notebook that only has `query` filled in.
- `stream_mode="updates"` means "after each box finishes, tell me what it changed," which is why you see each step print live.
- Each `step` looks like `{"check_weather": {"cloud_cover": 13.3, "nights_tried": 3}}`.

```python
        for node, update in step.items():
            extra = ""
            if node == "check_weather":
                extra = f"  (cloud cover: {update.get('cloud_cover')}%)"
            print(f"  -> {node}{extra}")
```
Print the box's name. For `check_weather`, also print the cloud cover. That's where `-> check_weather  (cloud cover: 100.0%)` came from.

```python
            if update and "plan" in update:
                plan = update["plan"]
```
If this box wrote a `plan`, save it.

```python
    print("\n" + (plan or "No plan produced."))
```
After everything finishes, print the plan (or a fallback message).

```python
if __name__ == "__main__":
    main()
```
Same trick as before: when this file is run directly, start `main()`.

---

## The other files

**`__init__.py`** (empty): its being there tells Python "this folder is a package." That's what lets the `.` imports (`from .graph import ...`) work.

**`requirements.txt`**: the shopping list for `pip install -r requirements.txt`. Each line is a library:
- `langgraph`, `langchain`: the AI and flowchart tools
- `langchain-anthropic`: the Claude connector (you can ignore it now that you're on Ollama)
- `skyfield`: astronomy, `numpy`: fast math, `requests`: websites
- `pydantic`: strict forms, `python-dotenv`: reads `.env`, `tzdata`: time zones on Windows

**`.env.example`**: a template showing what `.env` should look like. Your real `.env` holds your actual settings.

**`.gitignore`**: files Git should **never** upload if you put the project on GitHub:
- `.env`: it could contain secret API keys
- `__pycache__/`: Python's temporary files
- `*.bsp`: the 17 MB NASA file (anyone can re-download it)
- `.venv/`: your virtual environment (huge, and anyone can recreate it)

---

## The whole journey of one question

When you type
`python -m astro_copilot.main "What can I see tonight from Flagstaff with binoculars?"`:

1. **main.py** loads `.env`, builds the graph, and starts it with your question.
2. **parse_request** → the AI turns it into `{place: "Flagstaff", night: "2026-10-31", equipment: "binoculars"}`.
3. **locate** → Open-Meteo returns Flagstaff's latitude, longitude and time zone.
4. **check_weather** → 100% cloud → **next_night** → 86% → **next_night** → 13% ✅
5. **compute_visibility** → Skyfield works out where all 15 objects are, every 30 minutes, for that night.
6. **rank_targets** → drops anything too faint, scores the rest, keeps the top 6.
7. **write_plan** → the AI turns those numbers into a friendly plan.
8. **main.py** prints it.

## Try these to test your understanding

1. In `graph.py`, change `MAX_NIGHTS = 3` to `5`. What changes?
2. In `visibility.py`, change `MIN_ALT = 20.0` to `40.0`. Do fewer objects show up? Why?
3. Run `python -m astro_copilot.main "What can I see tonight from Flagstaff with my eyes?"` and compare the targets with the binoculars version. Which line in `graph.py` causes the difference?
4. Add a 16th object to `catalog.py`, e.g. the Double Cluster:
   `SkyObject("NGC869", "Double Cluster", "open cluster", 34.75, 57.13, 3.7),`
