"""Read map coordinates out of whatever the user pastes.

For places no database knows (a hilltop, a field, a small hamlet like Beluwakhan),
the user can copy the exact spot from Google Maps and paste it into the place box.
This understands the common ways coordinates get copied:

    29.3617, 79.6850                      Google Maps right-click (latitude, longitude)
    29.3617 N 79.6850 E                   with compass letters
    29°21'42"N 79°41'06"E                 degrees, minutes, seconds (Wikipedia, GPS apps)
    https://www.google.com/maps/@29.3617,79.685,15z     a Google Maps link
    Beluwakhan 29.3617, 79.6850           with a name of your own

Latitude = how far north (+) or south (-) of the equator, -90 to 90.
Longitude = how far east (+) or west (-) of Greenwich, -180 to 180.

Run this file to try it:  python -m astro_copilot.coords
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Spot:
    lat: float
    lon: float
    label: str  # a name the user typed next to the numbers ("" if none)

    def pretty(self) -> str:
        """'29.3617°N, 79.6850°E'"""
        return f"{abs(self.lat):.4f}°{'N' if self.lat >= 0 else 'S'}, " \
               f"{abs(self.lon):.4f}°{'E' if self.lon >= 0 else 'W'}"

    def name(self) -> str:
        """'Beluwakhan (29.3617°N, 79.6850°E)', or just the numbers without a label."""
        return f"{self.label} ({self.pretty()})" if self.label else self.pretty()


NUM = r"-?\d{1,3}(?:\.\d+)?"
DEC = r"-?\d{1,3}\.\d+"   # a number with a decimal point, like 29.3617

# Google Maps links hide the coordinates in a few different places
LINK_PATTERNS = [
    re.compile(rf"!3d({DEC})!4d({DEC})"),             # the exact pin of a place
    re.compile(rf"@({DEC}),({DEC})"),                 # the centre of the map view
    re.compile(rf"[?&](?:q|query|ll|center)=({DEC}),\s*({DEC})"),
]

# 29°21'42"N 79°41'06"E   (seconds are optional: 29°21'N 79°41'E)
DMS = re.compile(
    r"(\d{1,3})\s*°\s*(\d{1,2}(?:\.\d+)?)\s*['′’]\s*(?:(\d{1,2}(?:\.\d+)?)\s*(?:\"|″|”|'')\s*)?([NS])"
    r"[\s,]*"
    r"(\d{1,3})\s*°\s*(\d{1,2}(?:\.\d+)?)\s*['′’]\s*(?:(\d{1,2}(?:\.\d+)?)\s*(?:\"|″|”|'')\s*)?([EW])",
    re.IGNORECASE)

# 29.3617, 79.6850   or   29.3617°N 79.6850°E   (both numbers need a decimal point
# or a compass letter, so ordinary text like "M 13 on 12 11" isn't mistaken for a spot)
# A compass letter only counts when it stands alone: the "w" in "with" is not West.
DECIMAL = re.compile(
    rf"({NUM})\s*°?\s*(?:([NS])(?![A-Za-z]))?\s*[,;\s]\s*({NUM})\s*°?\s*(?:([EW])(?![A-Za-z]))?(?![\d.])",
    re.IGNORECASE)


def parse_coordinates(text: str) -> Spot | None:
    """A Spot if `text` contains coordinates, else None."""
    if not text:
        return None

    for pattern in LINK_PATTERNS:
        if m := pattern.search(text):
            return _checked(float(m[1]), float(m[2]), "")

    if m := DMS.search(text):
        lat = _from_dms(m[1], m[2], m[3]) * (-1 if m[4].upper() == "S" else 1)
        lon = _from_dms(m[5], m[6], m[7]) * (-1 if m[8].upper() == "W" else 1)
        return _checked(lat, lon, _label(text, m))

    for m in DECIMAL.finditer(text):
        lat_text, ns, lon_text, ew = m[1], m[2], m[3], m[4]
        if not (("." in lat_text and "." in lon_text) or (ns and ew)):
            continue
        lat = abs(float(lat_text)) * (-1 if (ns or "").upper() == "S" else 1) if ns else float(lat_text)
        lon = abs(float(lon_text)) * (-1 if (ew or "").upper() == "W" else 1) if ew else float(lon_text)
        if spot := _checked(lat, lon, _label(text, m)):
            return spot
    return None


def _from_dms(degrees: str, minutes: str, seconds: str | None) -> float:
    """Degrees, minutes, seconds -> decimal degrees: 29°21'42" -> 29.3617.
    (60 minutes in a degree, 60 seconds in a minute, like a clock.)"""
    return float(degrees) + float(minutes) / 60 + float(seconds or 0) / 3600


def _checked(lat: float, lon: float, label: str) -> Spot | None:
    """Only real places on Earth. (0, 0) is in the ocean and almost always a mistake."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return None
    return Spot(round(lat, 5), round(lon, 5), label)


def _label(text: str, match: re.Match) -> str:
    """Words typed around the numbers become the place's name: 'Beluwakhan 29.36, 79.68'."""
    rest = (text[:match.start()] + " " + text[match.end():]).strip(" ,;:-()")
    rest = re.sub(r"\s+", " ", rest)
    return rest[:60] if re.search(r"[A-Za-z]", rest) and "http" not in rest else ""


if __name__ == "__main__":
    for sample in ["29.3617, 79.6850", "Beluwakhan 29.3617, 79.6850", "29°21'42\"N 79°41'06\"E",
                   "33.8688 S, 151.2093 E", "https://www.google.com/maps/@29.3617,79.685,15z",
                   "Patiala", "123.4, 45.6"]:
        spot = parse_coordinates(sample)
        print(f"{sample!r:55} -> {spot.name() if spot else 'not coordinates'}")
