import argparse
import datetime as dt
import sys
from collections.abc import Callable

from . import config, google, maps, places, render, replan, times, trips, usage
from .errors import RouteError


def epilog(names: list[str]) -> str:
    return f"""\
times: {times.FORMS}. Always local time, Europe/Amsterdam.
--arrive plans backwards: the options arrive at or before that time.
Without --depart or --arrive it leaves now.

maps_url opens Google Maps at the --depart/--arrive time, or on "leave now"
without one or with --link-now.

places: a place name, address or station as free text, 'lat,lng', or a name
from $ROUTE_PLACES_FILE ({", ".join(names) if names else "none"}).

examples:
  route --from "Pathé Eindhoven" --to "Pathé Tilburg Stappegoor" --depart "2026-11-14 15:35" --json
  route --from "Pathé Tilburg Stappegoor" --to Helmond --arrive "2026-11-14 23:30" --json
  route --from 51.4416,5.4697 --to "Tilburg" --depart "tomorrow 09:00"

Google counts a fixed walk for each change between stops, often longer than a
change at a station takes. So each change that walks between nearby stops is
planned again as a quick change: from the next stop at arrival (--depart) or to
the previous stop by departure (--arrive). Such options have quick_change, a
walk cut short for that shows google_walk_min, and quick_changes says how many
changes were planned again and how many were left out (and why).

Each call sends at most $ROUTE_REQUESTS_PER_CALL Google Routes requests
(default {config.DEFAULT_REQUESTS_PER_CALL}), billed: don't loop over many times when one --depart
or --arrive answers the question.

setup: $ROUTE_GOOGLE_KEY_FILE names the file holding the Google Maps Platform key
(Routes API). At most $ROUTE_MAX_REQUESTS requests (default {config.DEFAULT_MAX_REQUESTS}) are sent
per $ROUTE_LIMIT_DAYS days (default {config.DEFAULT_LIMIT_DAYS}); the times of past requests are
kept in $XDG_STATE_HOME/route/requests.json.
"""


Fetch = Callable[[dict], dict]


def build_parser(names: list[str]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="route",
        description="Public transport options in the Netherlands, door to door.",
        epilog=epilog(names),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--from", dest="origin", required=True, metavar="PLACE")
    parser.add_argument("--to", dest="destination", required=True, metavar="PLACE")
    when = parser.add_mutually_exclusive_group()
    when.add_argument("--depart", metavar="TIME", help="leave at or after TIME (default: now)")
    when.add_argument("--arrive", metavar="TIME", help="arrive at or before TIME")
    parser.add_argument("--json", action="store_true", help="JSON output, for agents")
    parser.add_argument(
        "--link-now",
        action="store_true",
        help="maps_url opens on 'leave now', not at --depart/--arrive",
    )
    return parser


def plan(args, named: list[tuple[str, str]], fetch: Fetch, now: dt.datetime) -> dict:
    arrive = args.arrive is not None
    given = args.arrive or args.depart
    moment = (
        times.parse_moment(given, now=now.date()) if given else now.replace(second=0, microsecond=0)
    )
    google.check_window(moment, now)
    requests = config.requests_per_call()
    origin_at = places.lookup(args.origin, named)
    destination_at = places.lookup(args.destination, named)
    waypoints = places.waypoint(origin_at), places.waypoint(destination_at)
    response = fetch(google.request_body(*waypoints, moment, arrive=arrive))

    first = (response.get("routes") or [{}])[0].get("legs") or [{}]
    origin = trips.resolved(
        response, "origin", args.origin, _typed(origin_at) or first[0].get("startLocation")
    )
    destination = trips.resolved(
        response,
        "destination",
        args.destination,
        _typed(destination_at) or first[-1].get("endLocation"),
    )
    routes = response.get("routes", [])
    joined, quick_changes = replan.routes(
        routes, fetch, *waypoints, arrive=arrive, requests=requests - 1
    )
    routes = [*routes, *joined]
    found = trips.options(routes, args.origin, args.destination, moment, arrive=arrive)
    if not found:
        raise RouteError(
            f"Google found no public transport route from {args.origin!r} "
            f"to {args.destination!r} around {times.rfc3339(moment)}"
        )
    return {
        "from": origin,
        "to": destination,
        "arrive" if arrive else "depart": times.rfc3339(moment),
        "maps_url": (
            maps.timed_maps_url(origin_at, destination_at, moment, arrive=arrive)
            if given and not args.link_now
            else maps.maps_url(
                origin_at,
                destination_at,
                origin_place_id=origin.get("place_id"),
                destination_place_id=destination.get("place_id"),
            )
        ),
        "quick_changes": quick_changes,
        "options": found,
    }


def _typed(text: str) -> dict | None:
    point = places.latlng(text)
    return {"latLng": {"latitude": point[0], "longitude": point[1]}} if point else None


def _google(body: dict) -> dict:
    key = config.google_key()
    max_requests, days = config.limit()
    usage.spend(config.state_dir() / "requests.json", max_requests, days, dt.datetime.now(dt.UTC))
    return google.compute_routes(key, body)


def main(argv=None, fetch: Fetch = _google, now: dt.datetime | None = None) -> int:
    try:
        named = places.read_places(config.places_file())
    except RouteError as error:
        print(f"route: {error}", file=sys.stderr)
        return 1
    args = build_parser([name for name, _ in named]).parse_args(argv)
    try:
        result = plan(args, named, fetch, now or dt.datetime.now(times.TZ))
    except RouteError as error:
        print(f"route: {error}", file=sys.stderr)
        return 1
    print(render.as_json(result) if args.json else render.as_text(result))
    return 0
