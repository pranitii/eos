"""Geocoding + cloud-cover forecasts from Open-Meteo (free, no API key needed),
plus live air-quality readings from WAQI (free token, optional)."""
import math
import os
import unicodedata
from datetime import date, datetime, time, timedelta, timezone

import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WAQI_URL = "https://api.waqi.info/feed/geo:{lat};{lon}/"

# Only trust a live station if it's close by and its reading is recent.
MAX_STATION_KM = 50
MAX_READING_AGE_HOURS = 3

# Ground-level smoke (PM2.5, µg/m³) -> roughly how much haze that means overhead.
# In North India's winter smog, AOD is about PM2.5 / 120 (a rough rule of thumb).
# So PM2.5 100 counts like AOD 0.8 ("very hazy"), and a Diwali-night 300 like 2.5 ("smoky").
PM25_PER_AOD = 120
MAX_EFFECTIVE_AOD = 3.0

# Aerosol optical depth (AOD) = how much smoke, dust and haze the light passes through.
# Below each number, the sky gets that label. Above 1.0 it's "smoky".
HAZE_LEVELS = [(0.15, "clear"), (0.3, "slight haze"), (0.6, "hazy"), (1.0, "very hazy")]


def geocode(place: str, count: int = 5) -> list[dict]:
    """Turn a place name like 'Springfield' into a list of matching places.

    Many places share a name, so we return up to `count` matches (best first)
    and let the user pick. An empty list means nothing was found.

    Add a district, state or country after a comma to narrow it down:
    'Manora, Nainital' finds the Manora in Nainital district first, instead of
    the bigger Manoras in Maharashtra. Open-Meteo only searches by name, so we
    ask it for lots of matches and do the narrowing ourselves.
    """
    name, *hints = [part.strip() for part in place.split(",")]
    hints = [_plain(h) for h in hints if h]
    if not name:
        return []
    # Up to 100 matches in one request (no slower than asking for 8)
    resp = requests.get(GEOCODE_URL, params={"name": name, "count": 100}, timeout=10)
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if hints:
        # Best: matches every hint. Else: any hint. Else: nothing. Returning the
        # unfiltered list would quietly swap "Jibhi, Kullu" for a Jibhiāon in
        # another state; better to say "not found" so OpenStreetMap gets a try.
        every = [r for r in results if all(h in _region_text(r) for h in hints)]
        some = [r for r in results if any(h in _region_text(r) for h in hints)]
        results = every or some
    return _as_places(results[:count])


def _as_places(results: list[dict]) -> list[dict]:
    return [
        {
            # admin2 is the district (e.g. "Nainital") and admin1 the state
            # (e.g. "Uttarakhand"): together they tell apart places that share a name
            "name": _full_name(r),
            "lat": r["latitude"],
            "lon": r["longitude"],
            "timezone": r.get("timezone", "UTC"),
            "population": r.get("population"),  # used to guess light pollution
        }
        for r in results
    ]


def _plain(text: str) -> str:
    """Lowercase, without accents: 'Mānora' -> 'manora', so typing 'Manora' matches."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def _region_text(result: dict) -> str:
    """Everything that says where a match is (district, state, country), for hint matching."""
    keys = ("admin4", "admin3", "admin2", "admin1", "country", "country_code")
    return " ".join(_plain(str(result[k])) for k in keys if result.get(k))


def _full_name(result: dict) -> str:
    """'Manora, Nainital, Uttarakhand, India', skipping empty or repeated parts."""
    parts = []
    for key in ("name", "admin2", "admin1", "country"):
        part = result.get(key)
        if part and part not in parts:
            parts.append(part)
    return ", ".join(parts)


def timezone_at(lat: float, lon: float) -> str | None:
    """The time zone name (e.g. 'Asia/Kolkata') at a latitude/longitude.

    Used when the user shares their location instead of typing a place.
    Open-Meteo works it out for us when we ask with timezone='auto'.
    """
    params = {"latitude": lat, "longitude": lon, "hourly": "cloud_cover",
              "forecast_days": 1, "timezone": "auto"}
    try:
        resp = requests.get(FORECAST_URL, params=params, timeout=10)
        resp.raise_for_status()
        return resp.json().get("timezone")
    except (requests.RequestException, ValueError):
        return None


def night_cloud_cover(lat: float, lon: float, tz_name: str, night: date) -> float | None:
    """Average cloud cover (%) from 20:00 to 04:00 local time.

    Returns None if the night is beyond the forecast range or the API fails,
    so the caller can decide what "unknown weather" means.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "cloud_cover",
        "timezone": tz_name,   # makes the returned timestamps local time
        "forecast_days": 8,
    }
    try:
        resp = requests.get(FORECAST_URL, params=params, timeout=10)
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
    except (requests.RequestException, KeyError):
        return None
    return _night_average(hourly, "cloud_cover", night, digits=1)


def night_haze(lat: float, lon: float, tz_name: str, night: date) -> dict | None:
    """Smoke/haze forecast for the night (20:00 to 04:00), from Open-Meteo Air Quality.

    Clouds can be 0% while crop-burning smoke or dust still hides faint objects,
    so this is checked separately. Returns None if the forecast isn't available.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "aerosol_optical_depth,pm2_5",
        "timezone": tz_name,
        "forecast_days": 5,   # the air-quality forecast covers fewer days than weather
    }
    try:
        resp = requests.get(AIR_QUALITY_URL, params=params, timeout=10)
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
    except (requests.RequestException, KeyError):
        return None

    aod = _night_average(hourly, "aerosol_optical_depth", night, digits=2)
    if aod is None:
        return None
    return {
        "aerosol_optical_depth": aod,
        "pm2_5": _night_average(hourly, "pm2_5", night, digits=0),  # smoke particles, in µg/m³
        "rating": haze_rating(aod),
    }


def haze_rating(aod: float) -> str:
    for limit, label in HAZE_LEVELS:
        if aod < limit:
            return label
    return "smoky"


def live_air_quality(lat: float, lon: float) -> dict | None:
    """The latest measured PM2.5 from the nearest air-quality station (via WAQI).

    Forecasts can't know about sudden smoke like Diwali fireworks, but a station
    measures what's really in the air right now. In India, WAQI's stations come
    from CPCB (the Central Pollution Control Board).
    Returns None without a WAQI_TOKEN in .env, if the station is too far away or
    its reading is old, or if anything fails: then the forecast is used instead.
    """
    token = os.getenv("WAQI_TOKEN")
    if not token:
        return None
    try:
        resp = requests.get(WAQI_URL.format(lat=lat, lon=lon), params={"token": token}, timeout=10)
        resp.raise_for_status()
        body = resp.json()
        if body.get("status") != "ok":
            return None
        data = body["data"]
        pm25_aqi = data["iaqi"]["pm25"]["v"]
        station_lat, station_lon = data["city"]["geo"]
        measured_at = datetime.fromisoformat(data["time"]["iso"])
    except (requests.RequestException, KeyError, TypeError, ValueError):
        return None

    distance = _distance_km(lat, lon, float(station_lat), float(station_lon))
    age_hours = (datetime.now(timezone.utc) - measured_at).total_seconds() / 3600
    if distance > MAX_STATION_KM or age_hours > MAX_READING_AGE_HOURS:
        return None
    credits = [a["name"] for a in data.get("attributions", []) if a.get("name")]
    return {
        "pm2_5": pm25_from_us_aqi(float(pm25_aqi)),
        "aqi": data.get("aqi"),
        "station": data["city"]["name"],
        "distance_km": round(distance),
        "measured_at": measured_at.strftime("%H:%M"),
        "credit": "World Air Quality Index Project" + (f" / {credits[0]}" if credits else ""),
        "url": data["city"].get("url", "https://aqicn.org"),
    }


# WAQI reports PM2.5 as a US AQI score (0-500), not in µg/m³. These are the US EPA
# breakpoints (the long-standing ones WAQI's scale uses), to convert the score back.
_PM25_BREAKPOINTS = [  # (AQI low, AQI high, µg/m³ low, µg/m³ high)
    (0, 50, 0.0, 12.0), (51, 100, 12.1, 35.4), (101, 150, 35.5, 55.4),
    (151, 200, 55.5, 150.4), (201, 300, 150.5, 250.4), (301, 400, 250.5, 350.4),
    (401, 500, 350.5, 500.4),
]


def pm25_from_us_aqi(aqi: float) -> float:
    """US AQI score for PM2.5 -> PM2.5 in µg/m³ (e.g. 157 -> about 67)."""
    for aqi_lo, aqi_hi, pm_lo, pm_hi in _PM25_BREAKPOINTS:
        if aqi <= aqi_hi:
            aqi = max(aqi, aqi_lo)
            return round(pm_lo + (aqi - aqi_lo) * (pm_hi - pm_lo) / (aqi_hi - aqi_lo))
    return 500.0  # off the scale


def combine_haze(forecast: dict | None, live: dict | None) -> dict | None:
    """One haze verdict from the forecast (AOD, PM2.5) and a live reading (PM2.5).

    Smoke can sit low near the ground (cold, still Diwali nights) where AOD barely
    shows it, so we also turn ground-level PM2.5 into an equivalent AOD and use
    whichever is worse. A live station reading beats the forecast's PM2.5.
    """
    aod = (forecast or {}).get("aerosol_optical_depth")
    pm25 = live["pm2_5"] if live else (forecast or {}).get("pm2_5")
    if aod is None and pm25 is None:
        return None
    effective = max(aod or 0.0, (pm25 or 0.0) / PM25_PER_AOD)
    effective = round(min(effective, MAX_EFFECTIVE_AOD), 2)
    return {
        "aerosol_optical_depth": aod,
        "pm2_5": pm25,
        "effective_aod": effective,
        "rating": haze_rating(effective),
        "measured": live is not None,  # True = a real station reading, not a forecast
        "live": live,
    }


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line distance over the Earth's surface (the haversine formula)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def _night_average(hourly: dict, key: str, night: date, digits: int) -> float | None:
    """Average one hourly value over 20:00-04:00 local time. None if there's no data."""
    start = datetime.combine(night, time(20, 0))
    end = start + timedelta(hours=8)
    values = [
        value for stamp, value in zip(hourly.get("time", []), hourly.get(key) or [])
        if value is not None and start <= datetime.fromisoformat(stamp) <= end
    ]
    return round(sum(values) / len(values), digits) if values else None
