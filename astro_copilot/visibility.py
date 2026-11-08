"""Compute which catalog objects are well placed during a given night.

Pure astronomy, no LLM involved. Run this file directly to test it:
    python -m astro_copilot.visibility
"""
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import numpy as np
from skyfield import almanac
from skyfield.api import Star, load, wgs84

from .catalog import CATALOG, SkyObject

DARK_SUN_ALT = -12.0  # sun below this = dark enough (use -18 for full darkness)
MIN_ALT = 20.0        # objects lower than this are usually lost in haze
STEP_MINUTES = 30     # how finely we sample the night


@lru_cache
def _ephemeris():
    """Load timescale + planetary ephemeris once (de421.bsp is ~17 MB, cached locally)."""
    return load.timescale(), load("de421.bsp")


def _compass(az_deg: float) -> str:
    points = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return points[int((az_deg + 22.5) // 45) % 8]


def _night_samples(night: date, tz_name: str) -> list[datetime]:
    """Timestamps from 18:00 on `night` to 06:00 the next morning, local time."""
    start = datetime(night.year, night.month, night.day, 18, 0, tzinfo=ZoneInfo(tz_name))
    count = (12 * 60) // STEP_MINUTES + 1
    return [start + timedelta(minutes=i * STEP_MINUTES) for i in range(count)]


def compute_night(lat: float, lon: float, night: date, tz_name: str,
                  objects: list[SkyObject] = CATALOG) -> dict:
    ts, eph = _ephemeris()
    samples = _night_samples(night, tz_name)
    t = ts.from_datetimes(samples)
    observer = eph["earth"] + wgs84.latlon(lat, lon)
    obs_at = observer.at(t)  # observer position at every sample time

    sun_alt = obs_at.observe(eph["sun"]).apparent().altaz()[0].degrees
    dark = sun_alt < DARK_SUN_ALT
    if not dark.any():  # e.g. summer near the poles
        return {"dark_window": None, "moon": None, "objects": []}

    dark_idx = np.flatnonzero(dark)
    mid = int(dark_idx[len(dark_idx) // 2])
    moon_alt = obs_at.observe(eph["moon"]).apparent().altaz()[0].degrees
    moon = {
        "illumination": round(float(almanac.fraction_illuminated(eph, "moon", t[mid])), 2),
        "fraction_of_dark_time_up": round(float(np.mean(moon_alt[dark] > 0)), 2),
    }

    visible = []
    for obj in objects:
        star = Star(ra_hours=obj.ra_deg / 15.0, dec_degrees=obj.dec_deg)
        alt, az, _ = obs_at.observe(star).apparent().altaz()
        alt_dark = np.where(dark, alt.degrees, -90.0)  # ignore twilight samples
        best = int(np.argmax(alt_dark))
        peak = float(alt_dark[best])
        if peak < MIN_ALT:
            continue
        visible.append({
            "id": obj.id,
            "name": obj.name,
            "kind": obj.kind,
            "magnitude": obj.magnitude,
            "peak_altitude_deg": round(peak, 1),
            "peak_time": samples[best].strftime("%H:%M"),
            "direction_at_peak": _compass(float(az.degrees[best])),
            "azimuth_at_peak_deg": round(float(az.degrees[best]), 1),  # exact compass angle, for the sky map
            "hours_above_min_alt": float(np.sum(alt_dark >= MIN_ALT)) * STEP_MINUTES / 60,
        })

    return {
        "dark_window": (samples[dark_idx[0]].strftime("%H:%M"),
                        samples[dark_idx[-1]].strftime("%H:%M")),
        "moon": moon,
        "objects": visible,
    }


if __name__ == "__main__":
    import json
    # Flagstaff, Arizona: the world's first International Dark Sky City
    result = compute_night(35.20, -111.65, date.today(), "America/Phoenix")
    print(json.dumps(result, indent=2, default=float))
