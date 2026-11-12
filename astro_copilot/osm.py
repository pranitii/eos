"""A second place search: OpenStreetMap (via its free Nominatim service).

Open-Meteo's place list (GeoNames) misses some well-known villages, such as
Jibhi in Himachal Pradesh. OpenStreetMap, the map that volunteers build, often
has them. Its free search service has rules we must follow
(https://operations.osmfoundation.org/policies/nominatim/):

  - at most one request per second,
  - say who we are (the User-Agent below),
  - no search-as-you-type: the user has to ask for it, so the website shows a
    "Search OpenStreetMap" button instead of searching on every key press,
  - repeat searches should be cached rather than sent again,
  - credit "© OpenStreetMap contributors" wherever the results are shown.

Try it:  python -m astro_copilot.osm "Jibhi"
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from .weather import timezone_at

SEARCH_URL = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "Eos-stargazing/0.1 (personal learning project)"}
ATTRIBUTION = "© OpenStreetMap contributors"

# What the place itself is called in the address, most specific first
PLACE_KEYS = ("village", "hamlet", "town", "city", "suburb", "neighbourhood",
              "municipality", "locality", "isolated_dwelling")

_lock = threading.Lock()   # one search at a time, even if two people click at once
_last_request = 0.0
_cache: dict[str, list[dict]] = {}


def search_places(query: str, count: int = 6) -> list[dict]:
    """Places matching `query` on OpenStreetMap, in the same shape as geocode().

    'Jibhi' or 'Jibhi, Kullu' -> [{name: 'Jibhi, Kullu, Himachal Pradesh, India', ...}]
    Returns [] if nothing is found or the service can't be reached.
    """
    key = " ".join(query.lower().split())
    if key in _cache:
        return _cache[key]

    raw = _ask_nominatim(query, count)
    if raw is None:
        return []  # a failure isn't cached, so trying again later can work
    places = [p for p in (_to_place(r) for r in raw) if p]

    # Plans need the local time zone. Look them all up at the same time (in
    # parallel threads) so a list of 6 places doesn't take 6 times as long.
    with ThreadPoolExecutor(max_workers=6) as pool:
        zones = list(pool.map(lambda p: timezone_at(p["lat"], p["lon"]), places))
    results = [{**p, "timezone": tz} for p, tz in zip(places, zones) if tz]

    if len(_cache) > 500:
        _cache.clear()
    _cache[key] = results
    return results


def _ask_nominatim(query: str, count: int) -> list[dict] | None:
    global _last_request
    with _lock:
        wait = 1.0 - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)  # the one-request-per-second rule
        try:
            resp = requests.get(SEARCH_URL, headers=HEADERS, timeout=15, params={
                "q": query, "format": "jsonv2", "addressdetails": 1, "limit": count,
                "accept-language": "en"})
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError):
            return None
        finally:
            _last_request = time.monotonic()


def _to_place(result: dict) -> dict | None:
    """One Nominatim result -> {name, lat, lon, population, source}."""
    try:
        lat, lon = float(result["lat"]), float(result["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    address = result.get("address") or {}
    own_name = result.get("name") or next((address[k] for k in PLACE_KEYS if address.get(k)), "")
    district = address.get("state_district") or address.get("county")
    parts = []
    for part in (own_name, district, address.get("state"), address.get("country")):
        if part and part not in parts:
            parts.append(part)
    if not parts:
        parts = [result.get("display_name", "").split(",")[0]]
    return {"name": ", ".join(parts), "lat": round(lat, 5), "lon": round(lon, 5),
            "population": None, "source": "osm"}


if __name__ == "__main__":
    import sys
    for place in search_places(" ".join(sys.argv[1:]) or "Jibhi"):
        print(place)
