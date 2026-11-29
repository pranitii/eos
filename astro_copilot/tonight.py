"""The quick answer: "Is tonight worth going out, and what should I look at?"

No AI here. It downloads the forecasts once, checks 7 nights, gives each one a
Go / Maybe / Stay in verdict, and picks the best 3 things to see. So the website's
home screen is ready in seconds, while the AI plan (graph.py) takes minutes.
"""
import time as clock
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import requests
from skyfield import almanac
from skyfield.api import Star, wgs84
from skyfield.magnitudelib import planetary_magnitude

from .catalog import CATALOG, SHOWPIECES, needed_limit
from .darkness import sky_darkness
from .graph import DIFFUSE_KINDS, faintest_visible
from .visibility import DARK_SUN_ALT, MIN_ALT, _ephemeris
from .weather import (AIR_QUALITY_URL, FORECAST_URL, _night_average, combine_haze, haze_rating,
                      live_air_quality, timezone_at)

NIGHTS = 7
STEP = 15                # minutes between the moments we check
CLEAR, CLOUDY = 40, 70   # cloud %: up to 40 counts as clear, over 70 as cloudy
MIN_WINDOW = 60          # minutes of clear, dark sky that make a night worth it
EXTREME_HAZE = 2.5       # effective AOD this high hides nearly everything
CACHE_SECONDS = 600

DIRECTIONS = ["North", "North-east", "East", "South-east",
              "South", "South-west", "West", "North-west"]
PLANETS = [("moon", "Moon", "moon", -12.0), ("venus", "Venus", "planet", -4.0),
           ("mars", "Mars", "planet", 1.0), ("jupiter", "Jupiter", "planet", -2.3),
           ("saturn", "Saturn", "planet", 0.8)]
EPHEMERIS_NAME = {"mars": "mars", "jupiter": "jupiter barycenter",
                  "saturn": "saturn barycenter", "venus": "venus", "moon": "moon"}

# What each thing looks like: (your eyes, binoculars, a small telescope)
LOOKS = {
    "moon": ("Dark patches, the 'seas'.", "Craters along the line between light and dark.",
             "Mountains and crater walls in sharp detail."),
    "venus": ("A brilliant white point.", "A dazzling white point.", "A tiny disc with phases, like a small Moon."),
    "mars": ("A steady orange point.", "An orange point.", "A small orange disc."),
    "jupiter": ("A very bright, steady point.", "Up to four moons in a line beside it.",
                "Cloud bands, and four moons."),
    "saturn": ("A steady, golden point.", "A slightly oval golden point.", "The rings."),
    "M31": ("A faint smudge, from dark places only.", "A long oval glow.", "A bright centre with a wide glow."),
    "M33": ("Not visible for most people.", "A very faint round glow, from dark places.", "A large, faint glow."),
    "M45": ("A tiny dipper of about six stars.", "Dozens of blue-white stars.",
            "Too big to fit in one view: use your lowest power."),
    "M1": ("Not visible.", "A tiny faint smudge, from dark places.", "A faint oval patch."),
    "M42": ("A fuzzy 'star' below Orion's belt.", "A soft grey glow with small stars inside.",
            "A wide glowing cloud around four tiny stars."),
    "M44": ("A misty patch, from dark places.", "Dozens of stars, like a swarm of bees.",
            "Scattered stars: use your lowest power."),
    "M81": ("Not visible.", "A small faint oval, from dark places.", "An oval glow with a bright centre."),
    "M51": ("Not visible.", "A very faint patch, from dark places.", "Two glowing spots side by side."),
    "M3": ("Not visible for most people.", "A small fuzzy ball.", "A ball of tiny stars, grainy at the edges."),
    "M13": ("Barely visible, from dark places.", "A small fuzzy ball.", "A ball of hundreds of tiny stars."),
    "M7": ("A bright patch low in the south.", "Dozens of bright stars.", "Scattered bright stars."),
    "M8": ("A faint patch, from dark places.", "A glowing patch with a small star cluster.",
           "A glowing cloud split by a dark lane."),
    "M22": ("Barely visible, from dark places.", "A large fuzzy ball.", "A big ball of tiny stars."),
    "M57": ("Not visible.", "Looks like a faint star.", "A tiny smoke ring."),
    "M27": ("Not visible.", "A small faint patch.", "A glowing apple-core shape."),
}
# For everything else, by kind
LOOKS_BY_KIND = {
    "star": ("A bright, twinkling point.", "A bright point, with its colour easier to see.",
             "A brilliant point. Stars never show a disc."),
    "double star": ("Looks like one star.", "Usually still one star.", "Splits into two stars."),
    "open cluster": ("A faint misty patch, from dark places.", "A small group of stars or a misty patch.",
                     "A scattered group of stars."),
    "globular cluster": ("A faint fuzzy star, from dark places.", "A small fuzzy ball.",
                         "A round glow, brighter in the middle."),
    "nebula": ("A faint patch, from dark places.", "A faint glowing patch, from dark places.",
               "A soft grey glow."),
    "planetary nebula": ("Not visible.", "Looks like a faint star.", "A tiny grey disc."),
    "galaxy": ("Not visible for most people.", "A faint smudge, from dark places.",
               "A faint grey smudge, brighter in the middle."),
    "star cloud": ("A bright patch of the Milky Way, from dark places.", "A field packed with stars.",
                   "A rich field of stars: use your lowest power."),
}
SPECIAL = {
    "Mizar": ("One star, with a faint partner (Alcor) beside it.", "Mizar and Alcor, clearly apart.",
              "Mizar itself splits into two stars."),
    "Albireo": ("Looks like one star.", "Steady binoculars may show two.", "A gold star and a blue star."),
    "NGC869": ("A faint hazy patch.", "Two sparkling groups of stars.", "Two rich clusters: use your lowest power."),
    "NGC5139": ("A fuzzy star, low in the south.", "A large fuzzy ball.", "A huge ball of tiny stars."),
}
EQUIPMENT = ["naked_eye", "binoculars", "telescope"]

_cache: dict = {}


class ForecastError(Exception):
    """The weather service couldn't be reached, so we can't give an honest verdict."""


def _cached(key, fetch):
    """Remember good answers for 10 minutes. Failures (None) are never remembered."""
    hit = _cache.get(key)
    if hit and clock.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    value = fetch()
    if value is not None:
        if len(_cache) > 200:
            _cache.clear()
        _cache[key] = (clock.time(), value)
    return value


def _hourly(url: str, lat: float, lon: float, tz: str, fields: str, days: int) -> dict | None:
    params = {"latitude": lat, "longitude": lon, "hourly": fields, "timezone": tz,
              "forecast_days": days, "past_days": 1}  # past_days: after midnight, tonight began yesterday
    for _ in range(2):  # one retry: these free services sometimes drop a connection
        try:
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            return resp.json()["hourly"]
        except (requests.RequestException, KeyError, ValueError):
            continue
    return None


def tonight(lat: float, lon: float, tz: str | None, population: int | None,
            equipment: str, until: int, sky: str = "auto") -> dict:
    """Seven nights for one place. `until` = hours after 18:00 you can stay out (12 = all night)."""
    spot = (round(lat, 3), round(lon, 3))
    tz = tz or _cached(("tz", *spot), lambda: timezone_at(lat, lon))
    if tz is None:
        raise ForecastError
    with ThreadPoolExecutor(4) as pool:  # ask all the services at the same time
        clouds_job = pool.submit(_cached, ("cloud", *spot, tz), lambda: _hourly(
            FORECAST_URL, lat, lon, tz, "cloud_cover", 8))
        air_job = pool.submit(_cached, ("air", *spot, tz), lambda: _hourly(
            AIR_QUALITY_URL, lat, lon, tz, "aerosol_optical_depth,pm2_5", 7))
        live_job = pool.submit(_cached, ("live", *spot), lambda: live_air_quality(lat, lon))
        dark_job = pool.submit(sky_darkness, lat, lon, population, sky)
        clouds, air, live, darkness = (j.result() for j in (clouds_job, air_job, live_job, dark_job))
    if clouds is None:
        raise ForecastError

    now = datetime.now(ZoneInfo(tz))
    first = (now - timedelta(hours=6)).date()  # before 6 am it's still last night
    cloud_at = {stamp: c for stamp, c in zip(clouds["time"], clouds["cloud_cover"])}
    nights = [_one_night(lat, lon, tz, first + timedelta(days=i), now, cloud_at, air,
                         live if i == 0 else None, darkness, equipment, until)
              for i in range(NIGHTS)]
    return {"nights": nights, "sky": darkness, "timezone": tz, "now": now.strftime("%H:%M"),
            "next_good": next((i for i, n in enumerate(nights) if i and n["verdict"] == "go"), None)}


def _one_night(lat, lon, tz, night: date, now, cloud_at, air, live, darkness, equipment, until) -> dict:
    ts, eph = _ephemeris()
    start = datetime(night.year, night.month, night.day, 18, tzinfo=ZoneInfo(tz))
    samples = [start + timedelta(minutes=STEP * i) for i in range(12 * 60 // STEP + 1)]
    t = ts.from_datetimes(samples)
    here = (eph["earth"] + wgs84.latlon(lat, lon)).at(t)

    def altaz(body):
        alt, az, _ = here.observe(body).apparent().altaz()
        return alt.degrees, az.degrees

    dark = altaz(eph["sun"])[0] < DARK_SUN_ALT
    last = start + timedelta(hours=until)
    allowed = dark & np.array([now - timedelta(minutes=STEP) <= s <= last for s in samples])
    cloud = np.array([_number(cloud_at.get(s.strftime("%Y-%m-%dT%H:00"))) for s in samples])
    moon_alt = altaz(eph["moon"])[0]
    lit = float(almanac.fraction_illuminated(eph, "moon", t[len(samples) // 2]))

    forecast = None
    if air:
        aod = _night_average(air, "aerosol_optical_depth", night, 2)
        if aod is not None:
            forecast = {"aerosol_optical_depth": aod, "pm2_5": _night_average(air, "pm2_5", night, 0),
                        "rating": haze_rating(aod)}
    haze = combine_haze(forecast, live)

    # A clear hour or more beats a longer half-cloudy stretch
    window, patchy = _longest(allowed & (cloud <= CLEAR)), False
    if _minutes(window) < MIN_WINDOW:
        window, patchy = _longest(allowed & (cloud <= CLOUDY)), True
    if _minutes(window) < MIN_WINDOW:
        window = None

    inside = np.zeros(len(samples), bool)
    if window:
        inside[window[0]:window[1] + 1] = True
    over = inside if window else (allowed if allowed.any() else dark)
    known = cloud[over & ~np.isnan(cloud)]
    cloud_pct = round(float(known.mean())) if len(known) else None
    moon_up = float(np.mean(moon_alt[over] > 0)) if over.any() else 0.0
    glare = lit * moon_up

    verdict, reason = _verdict(dark.any(), allowed.any(), cloud_pct, window, patchy, haze, glare, darkness)
    targets = []
    if verdict != "stay" and window:
        targets = _best_three(eph, t, here, samples, inside, lit, glare, haze, darkness, equipment)
    if verdict == "go" and not targets:
        verdict, reason = "maybe", "The sky is clear, but nothing on our list is well placed."
    return {
        "date": night.isoformat(), "verdict": verdict, "reason": reason,
        "best": [samples[window[0]].strftime("%H:%M"), samples[window[1]].strftime("%H:%M")]
                if window and verdict != "stay" else None,
        "cloud": cloud_pct, "haze": haze, "moon": {"lit": round(lit, 2), "up": round(moon_up, 2)},
        "glare": round(glare, 2), "targets": targets,
    }


def _looks(oid: str, kind: str, mag: float, equipment: str) -> str:
    text = LOOKS.get(oid) or SPECIAL.get(oid) or LOOKS_BY_KIND[kind]
    return text[EQUIPMENT.index(equipment)]


def _number(value) -> float:
    return float("nan") if value is None else float(value)


def _longest(mask) -> tuple[int, int] | None:
    """First and last index of the longest run of True."""
    best = begin = None
    for i, ok in enumerate([*mask, False]):
        if ok and begin is None:
            begin = i
        elif not ok and begin is not None:
            if best is None or i - 1 - begin > best[1] - best[0]:
                best = (begin, i - 1)
            begin = None
    return best


def _minutes(window) -> int:
    return (window[1] - window[0]) * STEP if window else 0


def _verdict(gets_dark, time_left, cloud, window, patchy, haze, glare, darkness) -> tuple[str, str]:
    if not gets_dark:
        return "stay", "It doesn't get dark enough here that night."
    if not time_left:
        return "stay", "There's no dark time left before you need to be back."
    if cloud is None:
        return "maybe", "No cloud forecast for this night yet. Check again closer to the day."
    if window is None:
        return "stay", ("Too cloudy to see much." if cloud > CLEAR
                        else "There's less than an hour of dark, clear sky.")
    amount = (haze or {}).get("effective_aod") or 0
    rating = (haze or {}).get("rating")
    if amount >= EXTREME_HAZE:
        return "stay", "The smog is so heavy that almost nothing will show."
    if patchy:
        return "maybe", "Broken cloud. You may catch some gaps."
    if haze is None:
        return "maybe", "Skies look clear, but there's no smog forecast for this night yet."
    if rating in ("very hazy", "smoky"):
        return "maybe", "Few clouds, but heavy smog. Only bright things will show."
    if glare > 0.6:
        return "maybe", "Clear, but the bright Moon hides faint things."
    if rating == "hazy":
        return "go", "Clear with some haze. Stick to bright things."
    if (darkness or {}).get("bortle", 4) >= 7:
        return "go", "Clear. City lights hide faint things, but bright ones will show well."
    return "go", "Clear sky and clean air. A good night to go out."


def _best_three(eph, t, here, samples, inside, lit, glare, haze, darkness, equipment) -> list[dict]:
    limit = faintest_visible({"equipment": equipment, "sky_darkness": darkness, "haze": haze})
    haze_glow = min((haze or {}).get("effective_aod") or 0, 1.0)
    city_glow = max((darkness or {}).get("bortle", 4) - 4, 0) / 5

    bodies = [(o.id, o.name, o.kind, o.magnitude,
               Star(ra_hours=o.ra_deg / 15, dec_degrees=o.dec_deg)) for o in CATALOG]
    bodies += [(pid, name, kind, mag, eph[EPHEMERIS_NAME[pid]]) for pid, name, kind, mag in PLANETS]

    found = []
    for oid, name, kind, mag, body in bodies:
        if oid == "moon" and lit < 0.03:
            continue
        seen = here.observe(body)
        alt, az, _ = seen.apparent().altaz()
        up = np.where(inside, alt.degrees, -90.0)
        i = int(np.argmax(up))
        if up[i] < MIN_ALT:
            continue
        if kind == "planet":
            measured = float(planetary_magnitude(seen)[i])
            mag = mag if np.isnan(measured) else measured
        if needed_limit(kind, mag) > limit:
            continue  # too faint tonight with this equipment
        score = up[i] / 90 + min((limit - mag) / max(limit, 1.0), 1.0)
        if kind in DIFFUSE_KINDS:
            score -= 0.5 * glare + 0.5 * haze_glow + 0.6 * city_glow
        if oid in SHOWPIECES:
            score += 0.4
        if kind in ("star", "double star"):
            score -= 1.0  # easy but plain: only suggested when little else shows
        if kind in ("planet", "moon"):
            score += 0.2  # the easiest things for a beginner to find
        found.append({
            "id": oid, "name": name, "kind": kind, "magnitude": round(mag, 1),
            "time": samples[i].strftime("%H:%M"), "alt": round(float(up[i])),
            "direction": DIRECTIONS[int((az.degrees[i] + 22.5) // 45) % 8],
            "looks": _looks(oid, kind, mag, equipment), "score": float(score),
        })
    found.sort(key=lambda f: f["score"], reverse=True)
    return found[:3]
