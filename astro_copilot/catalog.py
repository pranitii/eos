"""A small starter catalog of bright deep-sky objects (J2000 coordinates).

This hand-picked list keeps Step 1 simple. Later you can swap it for the
full OpenNGC catalog (~14,000 objects) without changing any other code,
as long as each entry is still a SkyObject.
"""
import re
from dataclasses import dataclass

from .catalog_more import rows


@dataclass(frozen=True)
class SkyObject:
    id: str
    name: str
    kind: str         # galaxy, nebula, open cluster, globular cluster, ...
    ra_deg: float     # right ascension in degrees
    dec_deg: float    # declination in degrees
    magnitude: float  # lower = brighter


CATALOG: list[SkyObject] = [
    SkyObject("M31", "Andromeda Galaxy", "galaxy", 10.68, 41.27, 3.4),
    SkyObject("M33", "Triangulum Galaxy", "galaxy", 23.46, 30.66, 5.7),
    SkyObject("M45", "Pleiades", "open cluster", 56.75, 24.12, 1.6),
    SkyObject("M1", "Crab Nebula", "supernova remnant", 83.63, 22.01, 8.4),
    SkyObject("M42", "Orion Nebula", "nebula", 83.82, -5.39, 4.0),
    SkyObject("M44", "Beehive Cluster", "open cluster", 130.10, 19.67, 3.7),
    SkyObject("M81", "Bode's Galaxy", "galaxy", 148.89, 69.07, 6.9),
    SkyObject("M51", "Whirlpool Galaxy", "galaxy", 202.47, 47.20, 8.4),
    SkyObject("M3", "M3 Globular Cluster", "globular cluster", 205.55, 28.38, 6.2),
    SkyObject("M13", "Hercules Cluster", "globular cluster", 250.42, 36.46, 5.8),
    SkyObject("M7", "Ptolemy Cluster", "open cluster", 268.46, -34.79, 3.3),
    SkyObject("M8", "Lagoon Nebula", "nebula", 270.90, -24.38, 6.0),
    SkyObject("M22", "M22 Globular Cluster", "globular cluster", 279.10, -23.90, 5.1),
    SkyObject("M57", "Ring Nebula", "planetary nebula", 283.40, 33.03, 8.8),
    SkyObject("M27", "Dumbbell Nebula", "planetary nebula", 299.90, 22.72, 7.5),
]
SHOWPIECES = {o.id for o in CATALOG} | {"M11", "M35", "M41", "M104", "NGC869", "NGC5139"}  # the best sights win ties
CATALOG += [SkyObject(*row) for row in rows()]


def needed_limit(kind: str, magnitude: float) -> float:
    """How faint you must be able to see to notice this object. The light of a galaxy, nebula or
    cluster is spread out, so it's harder to see than a star of the same magnitude."""
    return magnitude + (0.0 if kind in ("star", "double star", "planet", "moon") else 1.0)


# Words that describe a KIND of object, not one specific object.
# "nebula" on its own shouldn't match "Crab Nebula".
GENERIC_WORDS = {"nebula", "galaxy", "cluster", "opencluster", "globularcluster",
                 "planetarynebula", "star", "stars", "doublestar", "clusters",
                 "galaxies", "nebulae", "starcluster", "globular", "moon",
                 "mercury", "venus", "mars", "jupiter", "saturn"}


def _squash(text: str) -> str:
    """Lowercase and keep only letters and digits: 'The Pleiades!' -> 'thepleiades'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find_object(text: str) -> SkyObject | None:
    """Find one object from loose text, e.g. 'M45', 'm 45', 'Messier 45',
    'pleiades', or 'M45 (The Pleiades)'. Returns None if nothing matches."""
    lowered = text.lower().replace("messier", "m")

    # 1. Look for a catalog ID like "m45" anywhere in the text.
    #    \b means "word edge", so "m3" won't wrongly match inside "m31".
    for obj in CATALOG:
        prefix, number = re.match(r"([A-Za-z]+)(\d*)", obj.id).groups()
        if number and re.search(rf"\b{prefix.lower()}\s*{number}\b", lowered):
            return obj

    # 2. Otherwise, match by name in either direction:
    #    "andromeda" is inside "andromedagalaxy", and
    #    "pleiades" is inside "thepleiadescluster".
    wanted = _squash(text)
    if not wanted or wanted in GENERIC_WORDS:
        return None
    for obj in CATALOG:  # an exact name wins: "Pinwheel Galaxy" isn't the Southern one
        if wanted == _squash(obj.name):
            return obj
    for obj in CATALOG:
        name = _squash(obj.name)
        # The object's name must appear as whole words, so "Las Vegas" isn't "Vega"
        if (len(wanted) >= 4 and wanted in name) or re.search(
                rf"\b{re.escape(obj.name.lower())}\b", lowered) or (obj.kind not in ("star", "double star")
                                                                      and name in wanted):
            return obj
    return None
