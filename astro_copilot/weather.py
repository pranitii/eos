"""Geocoding + cloud-cover forecasts from Open-Meteo (free, no API key needed)."""
from datetime import date, datetime, time, timedelta

import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# Aerosol optical depth (AOD) = how much smoke, dust and haze the light passes through.
# Below each number, the sky gets that label. Above 1.0 it's "smoky".
HAZE_LEVELS = [(0.15, "clear"), (0.3, "slight haze"), (0.6, "hazy"), (1.0, "very hazy")]


def geocode(place: str, count: int = 5) -> list[dict]:
    """Turn a place name like 'Springfield' into a list of matching places.

    Many places share a name, so we return up to `count` matches (best first)
    and let the user pick. An empty list means nothing was found.
    """
    resp = requests.get(GEOCODE_URL, params={"name": place, "count": count}, timeout=10)
    resp.raise_for_status()
    results = resp.json().get("results") or []
    return [
        {
            # admin1 is the state/province, e.g. "Illinois", which tells
            # apart places with the same name in the same country
            "name": ", ".join(p for p in (r.get("name"), r.get("admin1"), r.get("country")) if p),
            "lat": r["latitude"],
            "lon": r["longitude"],
            "timezone": r.get("timezone", "UTC"),
            "population": r.get("population"),  # used to guess light pollution
        }
        for r in results
    ]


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


def _night_average(hourly: dict, key: str, night: date, digits: int) -> float | None:
    """Average one hourly value over 20:00-04:00 local time. None if there's no data."""
    start = datetime.combine(night, time(20, 0))
    end = start + timedelta(hours=8)
    values = [
        value for stamp, value in zip(hourly.get("time", []), hourly.get(key) or [])
        if value is not None and start <= datetime.fromisoformat(stamp) <= end
    ]
    return round(sum(values) / len(values), digits) if values else None
