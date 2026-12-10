import re
from pathlib import Path

from .errors import RouteError

_LATLNG = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


def latlng(text: str) -> tuple[float, float] | None:
    """`lat,lng` as numbers, or None when the text is a name or address."""
    match = _LATLNG.match(text)
    if not match:
        return None
    lat, lng = float(match[1]), float(match[2])
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise RouteError(f"{text!r} is not a valid lat,lng")
    return lat, lng


def read_places(path: Path | None) -> list[tuple[str, str]]:
    """The named places, in file order: one `name: place` per line, the place
    optionally in quotes. Blank lines and lines starting with `#` are skipped."""
    if path is None:
        return []
    try:
        text = path.read_text()
    except OSError as error:
        raise RouteError(
            f"cannot read the places file {path} ($ROUTE_PLACES_FILE): {error.strerror}"
        ) from None
    named = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, colon, place = line.partition(":")
        name, place = name.strip(), _unquote(place.strip())
        if not (colon and name and place):
            raise RouteError(f"{path} line {number}: expected 'name: place'")
        named.append((name, place))
    return named


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1].strip()
    return text


def lookup(text: str, named: list[tuple[str, str]]) -> str:
    """The place a name in the places file stands for (case-insensitive), or
    the text itself."""
    key = text.strip().casefold()
    return next((place for name, place in named if name.casefold() == key), text)


def waypoint(text: str) -> dict:
    """The Google Routes `Waypoint` for what was typed after --from / --to."""
    if not text.strip():
        raise RouteError("empty place")
    if point := latlng(text):
        return {"location": {"latLng": {"latitude": point[0], "longitude": point[1]}}}
    return {"address": text.strip()}
