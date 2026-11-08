"""How dark is the sky at a place? (light pollution)

Astronomers rate sky darkness on the Bortle scale:
    1 = pristine dark site ... 9 = inner-city sky.
The brighter the sky, the fewer stars you can see.

We work it out in one of four ways, best first:
  1. The user chose it themselves (e.g. "I'll drive to a dark site").
  2. A satellite light-pollution map: the World Atlas of artificial sky brightness
     (Falchi et al. 2016), read offline with the free `bortlefinder` package.
     Optional: see README for the one-time setup.
  3. A rough guess from the town's population (bigger town = brighter sky).
  4. Unknown: return None, and the rest of the app assumes a fairly dark sky.
"""
# What the user can pick on the website, and the Bortle class we use for it
CHOICES = {"city": 8, "suburbs": 6, "village": 4, "dark": 2}

# Faintest star you can see with your eyes for each Bortle class.
# Binoculars and telescopes add a fixed amount on top (see graph.py).
NAKED_EYE_LIMIT = {1: 7.4, 2: 7.0, 3: 6.5, 4: 6.0, 5: 5.5, 6: 5.0, 7: 4.5, 8: 4.0, 9: 3.5}

LABELS = {
    1: "Excellent dark site", 2: "Truly dark site", 3: "Rural sky",
    4: "Rural/suburban sky", 5: "Suburban sky", 6: "Bright suburban sky",
    7: "Suburban/urban sky", 8: "City sky", 9: "Inner-city sky",
}


def sky_darkness(lat: float, lon: float, population: int | None = None,
                 choice: str = "auto") -> dict | None:
    """Return {bortle, label, sqm, source} for this place, or None if unknown."""
    if choice in CHOICES:
        return _result(CHOICES[choice], None, "your choice")

    sqm = sky_brightness_from_map(lat, lon)
    if sqm is not None:
        return _result(bortle_from_sqm(sqm), sqm, "satellite light-pollution map")

    if population:
        return _result(bortle_from_population(population), None, "rough guess from population")

    return None


def sky_brightness_from_map(lat: float, lon: float) -> float | None:
    """Look up how bright the sky is here on the World Atlas light-pollution map.

    Returns sky brightness in mag/arcsec² (often written SQM, after the
    "Sky Quality Meter"): about 22 is pristine, 18 is a city.
    Returns None if the `bortlefinder` package isn't installed, its map data
    hasn't been downloaded yet, or the lookup fails, so the app can fall back
    to a guess instead of crashing.
    """
    try:
        import bortlefinder  # optional: pip install bortlefinder (see README)
    except ImportError:
        return None
    try:
        estimate = bortlefinder.estimate(lat=lat, lon=lon)
        sqm = float(estimate.sqm)
    except Exception:  # e.g. FileNotFoundError: the map data isn't downloaded yet
        return None
    return round(sqm, 2)


def bortle_from_sqm(sqm: float) -> int:
    """Bortle class from sky brightness (the scale lightpollutionmap.info uses)."""
    for limit, bortle in [(21.99, 1), (21.89, 2), (21.69, 3), (20.49, 4),
                          (19.50, 5), (18.94, 6), (18.38, 7), (17.80, 8)]:
        if sqm >= limit:
            return bortle
    return 9


def bortle_from_population(population: int) -> int:
    """A rough guess: bigger towns light up the sky more. (Only used without a map.)"""
    for limit, bortle in [(5_000_000, 9), (1_000_000, 8), (200_000, 7),
                          (50_000, 6), (10_000, 5)]:
        if population >= limit:
            return bortle
    return 4


def _result(bortle: int, sqm: float | None, source: str) -> dict:
    return {
        "bortle": bortle,
        "label": LABELS[bortle],
        "sqm": sqm,
        "naked_eye_limit": NAKED_EYE_LIMIT[bortle],
        "source": source,
    }
