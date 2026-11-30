"""Google counts a fixed walk for every change between two stops, and at a
station that walk is often longer than the change really takes. A connection
leaving within it is never offered. So for a change that walks between nearby
stops, the trip is planned again from the next ride's stop, from the moment
the previous ride arrives, and the two halves are joined. With --arrive it is
the mirror: planned again to the previous ride's stop, arriving by when the
next ride leaves.

Google's walk is then longer than the time there is. trips.py cuts it to fit
and marks it, which makes the change a tight transfer. Joined routes carry
`quick_change`, and the report says how many changes were planned again."""

import datetime as dt
import math
from itertools import pairwise

from . import google, trips
from .errors import RouteError

QUICK_CHANGE = dt.timedelta(minutes=2)
NEARBY_M = 500


def routes(
    found: list[dict], fetch, origin: dict, destination: dict, *, arrive: bool, requests: int
) -> tuple[list[dict], dict]:
    """Routes joined from `found` and new plans around its station changes,
    sending at most `requests`, and a report of what was planned again."""
    changes = _changes(found, arrive)
    report = {"found": len(changes), "planned": 0}
    joined = []
    for (stop, moment), parts in changes[:requests]:
        point = {"location": {"latLng": {"latitude": stop[0], "longitude": stop[1]}}}
        body = google.request_body(
            origin if arrive else point, point if arrive else destination, moment, arrive=arrive
        )
        try:
            response = fetch(body)
        except RouteError as error:
            report["error"] = str(error)
            break
        report["planned"] += 1
        for route in response.get("routes", []):
            steps = trips.steps(route)
            joined += [
                {
                    "legs": [{"steps": [*steps, *part] if arrive else [*part, *steps]}],
                    "quick_change": True,
                }
                for part in parts
            ]
    report["left_out"] = report["found"] - report["planned"]
    return joined, report


def _changes(found, arrive):
    """((stop, moment), parts) per change worth planning again: the stop and
    moment to plan from (or with --arrive, to), and the parts of the routes
    that the new plans join on to."""
    changes = {}
    for route in found:
        steps = trips.steps(route)
        rides = [i for i, step in enumerate(steps) if trips.is_ride(step)]
        for a, b in pairwise(rides):
            came, goes = (steps[i]["transitDetails"]["stopDetails"] for i in (a, b))
            arrived, leaves = trips.local(came["arrivalTime"]), trips.local(goes["departureTime"])
            walk = sum(trips.seconds(step.get("staticDuration")) for step in steps[a + 1 : b])
            here, there = _point(came["arrivalStop"]), _point(goes["departureStop"])
            if (
                walk <= QUICK_CHANGE.total_seconds()
                or leaves - arrived <= QUICK_CHANGE
                or not here
                or not there
                or _metres(here, there) > NEARBY_M
            ):
                continue
            # One plan per stop name: a bus station has a platform per line, all named alike.
            if arrive:
                stop, point, moment = came["arrivalStop"], here, leaves - QUICK_CHANGE
                part = steps[a + 1 :]
            else:
                stop, point, moment = goes["departureStop"], there, arrived + QUICK_CHANGE
                part = steps[:b]
            name = stop.get("name")
            change = changes.setdefault((name or point, moment), (point, []))
            change[1].append(part)
    ordered = sorted(changes.items(), key=lambda change: change[0][1], reverse=arrive)
    return [((point, moment), parts) for (_, moment), (point, parts) in ordered]


def _point(stop):
    latlng = stop.get("location", {}).get("latLng")
    return (latlng["latitude"], latlng["longitude"]) if latlng else None


def _metres(a, b):
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    return 6_371_000 * math.hypot((lng2 - lng1) * math.cos((lat1 + lat2) / 2), lat2 - lat1)
