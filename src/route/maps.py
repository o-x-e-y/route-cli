import datetime as dt
from urllib.parse import quote, urlencode

from .places import latlng


def _param(text: str) -> str:
    point = latlng(text)
    return f"{point[0]},{point[1]}" if point else text.strip()


def maps_url(
    origin: str,
    destination: str,
    *,
    origin_place_id: str | None = None,
    destination_place_id: str | None = None,
) -> str:
    """A documented Maps URL (no key, not billed). It has no time parameter, so
    it opens on "leave now"."""
    params = {
        "api": "1",
        "origin": _param(origin),
        "destination": _param(destination),
        "travelmode": "transit",
    }
    if origin_place_id:
        params["origin_place_id"] = origin_place_id
    if destination_place_id:
        params["destination_place_id"] = destination_place_id
    return "https://www.google.com/maps/dir/?" + urlencode(params)


def timed_maps_url(origin: str, destination: str, moment: dt.datetime, *, arrive: bool) -> str:
    """A Maps link that opens at the planned time. The `data=` part is
    undocumented: `6e1` is arrive by, `6e0` depart at, and `8j` is the local
    wall-clock time written as if it were UTC. It can't carry place IDs."""
    seconds = int(moment.replace(tzinfo=dt.UTC).timestamp())
    return (
        f"https://www.google.com/maps/dir/{quote(_param(origin), safe='')}"
        f"/{quote(_param(destination), safe='')}"
        f"/data=!4m6!4m5!2m3!6e{1 if arrive else 0}!7e2!8j{seconds}!3e3"
    )
