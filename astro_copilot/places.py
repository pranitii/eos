"""Place search from two independent sources, merged and cross-checked.

- Photon (photon.komoot.io, OpenStreetMap data): built for search-as-you-type and knows
  small villages. In our test of 42 places it found 41; Open-Meteo found 25.
- Open-Meteo (GeoNames data): knows populations, and checks Photon's locations.

Nothing is hard-coded. If one service is down, the other one answers alone.
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from .weather import _distance_km, _plain, geocode, timezone_at

PHOTON_URL = "https://photon.komoot.io/api/"
HEADERS = {"User-Agent": "Eos-stargazing/0.1 (student project)"}
NEAR = {"lat": 30.3, "lon": 77.5, "zoom": 6}  # our users are in North India: a nudge, not a filter
SAME_KM, AGREE_KM = 25, 5
SETTLEMENTS = ("city", "town", "village", "hamlet", "suburb", "locality", "isolated_dwelling", "neighbourhood")
BIG = 500_000

_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def search(query: str, count: int = 20) -> list[dict]:
    """Best matches first. Raises requests.RequestException only if both sources fail."""
    name, *rest = [part.strip() for part in query.split(",")]
    hints = [_plain(h) for h in rest if h]
    if not name:
        return []
    with ThreadPoolExecutor(2) as pool:
        photon_job, meteo_job = pool.submit(_photon, query), pool.submit(geocode, query, 100)
        photon, meteo, problem = [], [], None
        try:
            photon = photon_job.result()
        except (requests.RequestException, ValueError, KeyError) as exc:
            problem = exc
        try:
            meteo = meteo_job.result()
        except (requests.RequestException, ValueError, KeyError) as exc:
            if problem:  # both are down: say so instead of "no such place"
                raise requests.ConnectionError("place search unavailable") from exc

    photon = [p for p in photon if all(h in p["_region"] for h in hints)]
    merged = []
    for p in photon:
        i = next((i for i, m in enumerate(merged) if _same(p, m)), None)
        if i is None:
            merged.append(dict(p))
        elif merged[i]["_kind"] not in SETTLEMENTS and p["_kind"] in SETTLEMENTS:
            merged[i] = {**p, "_rank": merged[i]["_rank"]}  # the village itself beats an area with its name
    for m in meteo:
        twin = next((p for p in merged if _same(p, m)), None)
        if twin is None:
            merged.append({**m, "_kind": "place", "_country": "IN" if m["name"].endswith("India") else "", "_rank": 50})
            continue
        twin["population"] = twin["population"] or m["population"]
        apart = _distance_km(twin["lat"], twin["lon"], m["lat"], m["lon"])
        twin["confirmed"] = twin.get("confirmed") or apart <= AGREE_KM
        if twin["_kind"] not in SETTLEMENTS and not twin.get("_fixed"):
            # Photon gave an area (e.g. a whole district): Open-Meteo's point is the town itself
            twin.update(lat=m["lat"], lon=m["lon"], timezone=m["timezone"], _fixed=True, confirmed=False)

    wanted = _plain(name)

    def order(p):
        own = _plain(p["name"].split(",")[0])
        big = (p["population"] or 0) >= BIG
        exact = 0 if own == wanted else 1 if own.startswith(wanted) else 2
        home = p["_country"] == "IN" or big
        area = p["_kind"] not in SETTLEMENTS and p["_kind"] != "place"
        # Same-named places: one that both sources know first, then Photon's own ranking
        return (exact, not home, not big, not p.get("confirmed"), area, p["_rank"])

    merged.sort(key=order)
    top = merged[:count]
    _add_timezones(top)
    return [{k: v for k, v in p.items() if not k.startswith("_")} for p in top if p["timezone"]]


def _same(a: dict, b: dict) -> bool:
    return (_plain(a["name"].split(",")[0]) == _plain(b["name"].split(",")[0])
            and _distance_km(a["lat"], a["lon"], b["lat"], b["lon"]) < SAME_KM)


def _photon(query: str) -> list[dict]:
    key = " ".join(query.lower().split())
    with _lock:
        hit = _cache.get(key)
    if hit and time.time() - hit[0] < 24 * 3600:
        return hit[1]
    resp = requests.get(PHOTON_URL, headers=HEADERS, timeout=6,
                        params={"q": query, "limit": 15, "lang": "en", **NEAR})
    resp.raise_for_status()
    found = []
    for rank, f in enumerate(resp.json()["features"]):
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        if not p.get("name") or p.get("osm_key") in ("highway", "railway", "shop", "office"):
            continue
        parts = []
        for part in (p["name"], p.get("county") or p.get("district") or p.get("city"), p.get("state"), p.get("country")):
            if part and part not in parts:
                parts.append(part)
        region = " ".join(_plain(str(p[k])) for k in ("city", "district", "county", "state", "country") if p.get(k))
        found.append({"name": ", ".join(parts), "lat": round(lat, 5), "lon": round(lon, 5), "timezone": None,
                      "population": None, "source": "osm", "_kind": p.get("osm_value", ""),
                      "_country": p.get("countrycode", ""), "_region": region, "_rank": rank})
    with _lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[key] = (time.time(), found)
    return found


def _add_timezones(results: list[dict]) -> None:
    """India has one time zone; for places elsewhere we have to look it up."""
    ask = []
    for p in results:
        if not p["timezone"]:
            if p["_country"] == "IN":
                p["timezone"] = "Asia/Kolkata"
            else:
                ask.append(p)
    ask = ask[:6]
    if ask:
        with ThreadPoolExecutor(6) as pool:
            for p, tz in zip(ask, pool.map(lambda q: timezone_at(q["lat"], q["lon"]), ask)):
                p["timezone"] = tz
