# route

**Door-to-door public transport in the Netherlands, in one answer.** Give
`route` two places and a time to leave or arrive by. It returns the options:
trains, buses, trams and metros, with the walks between them, transfers and a
Google Maps link. The timetables come from Google. `--arrive` plans backwards
from a fixed time, such as a film, a shift or the last train home. The JSON
output is made for scripts and AI assistants. It plans ahead: no platforms or
live delays. You need your own Google Maps API key.

```sh
route --from "Pathé Eindhoven" --to "Pathé Tilburg Stappegoor" --depart "2026-11-14 15:35" --json
route --from "Pathé Tilburg Stappegoor" --to Helmond --arrive "2026-11-14 23:30" --json
```

## Flags

| flag | |
|---|---|
| `--from PLACE`, `--to PLACE` | free text (place name, address, station, town), `lat,lng`, or a name from the places file (see below) |
| `--depart TIME` | options leaving at or after TIME |
| `--arrive TIME` | options arriving at or before TIME. Plans **backwards** from a fixed time: use it when something starts at T (a film, a shift), or for the last train home |
| `--json` | JSON output. Use this. Without it you get a short text summary |
| `--link-now` | `maps_url` opens on "leave now" instead of at the given time |

At most one of `--depart` / `--arrive`; with neither it leaves now. TIME is local time
(Europe/Amsterdam) as `'DATE HH:MM'`, with DATE as `YYYY-MM-DD`, `MM-DD`,
`DD` (the next such date), `today`, `tomorrow` or `+N` days. Google only
plans from 7 days back to 100 days ahead.

Every call sends 1 to 5 billed Google requests (see quick changes below;
the 5 is `$ROUTE_REQUESTS_PER_CALL`).
Ask once with the time that matters rather than scanning many times.

## Named places

`$ROUTE_PLACES_FILE` names a file with one `name: place` per line, where
the place is anything `--from` and `--to` take: free text or `lat,lng`,
optionally in quotes. Blank lines and lines starting with `#` are skipped.

```
bus-stop: 53.2194,6.5665
office: "Stationsplein 1, 9726 AE Groningen"
```

`--from bus-stop` then plans from those coordinates. Names match
case-insensitively and win over free text, so a name can stand for a
specific building in a town of that name. `from.query` and the first and
last walk show the name, but `maps_url` holds the place itself. The file is
read on every run, so it can be a secret that never enters the Nix store.
`route --help` lists the names, not the places.

## Quick changes

Google counts a fixed walk for every change between two stops, and at a
station that walk is often longer than the change takes. A bus leaving
within it is never offered, so you get a later one. For each change that
walks more than 2 minutes between stops under 500 m apart, `route` plans
again as if the change took 2 minutes: from the next ride's stop when the
previous ride arrives (`--depart`), or to the previous ride's stop by when
the next one leaves (`--arrive`). It joins the halves and adds any faster
or later option to the list, marked `"quick_change": true`. That is at most
`$ROUTE_REQUESTS_PER_CALL` − 1 extra requests (4 by default), the changes
nearest the asked time first.

`quick_changes` at the top level says what happened: `found` changes worth
planning again, `planned` of them were, `left_out` were not. Left out
without an `error` means the per-call limit; with one, a request failed
(e.g. `local limit reached`) and the rest were not tried. The options are
still Google's own then, just without those quick changes. The text output
says the same on its fourth line.

In a quick-change option the walk is cut to the time there is and carries
`google_walk_min`, Google's own estimate. The ride after it then has 0 min
wait, so it counts as a tight transfer and Google's slower, safer option
stays in the list too.

## JSON

```json
{
  "from": {"query": "Pathé Eindhoven", "lat": 51.440527, "lng": 5.480802,
           "place_id": "ChIJw6PJ3RzZxkcR6E-OfD8Td0I",
           "types": ["establishment", "movie_theater", "point_of_interest"]},
  "to": {"query": "Pathé Tilburg Stappegoor", "lat": 51.539557, "lng": 5.075946,
         "place_id": "ChIJg2kuiFC-xkcR9d4ABWTtpnk", "types": ["establishment", "movie_theater", "point_of_interest"]},
  "depart": "2026-11-14T15:35:00+01:00",
  "maps_url": "https://www.google.com/maps/dir/Path%C3%A9%20Eindhoven/Path%C3%A9%20Tilburg%20Stappegoor/data=!4m6!4m5!2m3!6e0!7e2!8j1794670500!3e3",
  "options": [
    {
      "depart": "2026-11-14T15:41:00+01:00",
      "arrive": "2026-11-14T16:54:00+01:00",
      "duration_min": 73,
      "ride_min": 44,
      "wait_min": 9,
      "walk_min": 20,
      "transfers": 1,
      "tightest_transfer_min": 9,
      "legs": [
        {"mode": "walk", "from": "Pathé Eindhoven", "to": "Eindhoven Centraal",
         "depart": "2026-11-14T15:41:00+01:00", "arrive": "2026-11-14T15:51:00+01:00", "duration_min": 10},
        {"mode": "train", "line": "Sprinter", "headsign": "Tilburg Universiteit",
         "operator": "Nederlandse Spoorwegen", "from": "Eindhoven Centraal", "to": "Tilburg",
         "depart": "2026-11-14T15:51:00+01:00", "arrive": "2026-11-14T16:20:00+01:00", "duration_min": 29},
        {"mode": "walk", "from": "Tilburg", "to": "Tilburg, Centraal Station", "...": "..."},
        {"mode": "bus", "line": "1", "headsign": "ETZ Elisabeth", "operator": "Bravo (Arriva)",
         "from": "Tilburg, Centraal Station", "to": "Tilburg, Stappegoor/IJsbaan", "...": "...",
         "wait_min": 9},
        {"mode": "walk", "from": "Tilburg, Stappegoor/IJsbaan", "to": "Pathé Tilburg Stappegoor", "...": "..."}
      ]
    }
  ]
}
```

- `from` / `to` show what the free text resolved to. There is no resolved
  name, so check `types`, the coordinates, and the first and last stop in
  the legs. A `locality` when you meant a building means it matched the
  town. "Eindhoven Centraal" matches a `bar` near the station, while
  "Station Eindhoven Centraal" gives the `train_station`. When `types` is
  not what you meant, ask again with a more specific name or `lat,lng`.
  `lat` / `lng` may be snapped to the nearest road. `place_id` and `types`
  are missing for `lat,lng` input.
- `depart` or `arrive` at the top level is the time you asked for.
- `quick_changes` (`{"found": 4, "planned": 4, "left_out": 0}`) and
  `quick_change` on an option: see quick changes above.
- `options` are sorted by departure. An option is left out when another one
  leaves no earlier, arrives no later, and has no more transfers and no
  more tight transfers (under 5 minutes). Walking doesn't count: leaving
  later and walking to a stop beats waiting at one. What remains are real
  trade-offs, so pick by what matters for the trip.
- Option `depart` is when to leave the starting point, walk included.
  `arrive` is when you reach the destination, walk included.
- `mode` is `walk`, `train`, `bus`, `tram`, `metro`, `ferry`, or Google's
  vehicle type in lower case for anything rarer. `line` is the product for
  trains (`Intercity`, `Sprinter`) and the line number for buses and trams.
  `headsign` is the direction shown on the vehicle. `operator` can be
  foreign: `De Lijn` is a Belgian bus.
- `ride_min`, `wait_min` and `walk_min` split the option's `duration_min`:
  time on board, time waiting between rides, and time on foot. They always
  add up to `duration_min`.
- `wait_min` on a ride is the time spent waiting for it after the previous
  ride and any walk in between.
- `google_walk_min` on a walk means Google needs that many minutes for it,
  more than the `duration_min` there is: a quick change (see above). Check
  whether that change is doable, for instance a bus station next to the
  railway station.
  `tightest_transfer_min` is the shortest of those waits, and is missing
  when there is no transfer. Under 5 minutes, one minute of delay can cost
  the connection.
- All times are ISO 8601 with the Amsterdam offset, on whole minutes. Walks
  are rounded up, so an option can leave a minute before the `--depart`
  time.
- `maps_url` opens the route in Google Maps (phone or desktop). It's the
  same link for every option, and Maps doesn't show quick-change options.
  It opens at the given time (arrive by for
  `--arrive`, depart at for `--depart`), which is what a calendar event
  for a planned trip wants. That link uses an undocumented Maps URL format
  and can't carry place IDs. Without a time, or with `--link-now`, it's the
  documented link with place IDs, which opens on "leave now".

## Errors

Errors go to stderr as `route: ...`, with exit code 1. Bad flags exit with 2.

- `Google could not find --from '...'`: rephrase the place (add the town)
  or pass `lat,lng`.
- `cannot read the places file ...` or `... line N: expected 'name: place'`:
  fix `$ROUTE_PLACES_FILE`.
- `Google found no public transport route ...`: nothing runs then, e.g. at
  night.
- `Google quota reached` or `local limit reached`: stop. Don't retry, and
  tell the user. The local message says when the next request is allowed.

## Setup

| variable | |
|---|---|
| `ROUTE_GOOGLE_KEY_FILE` | file holding the Google Maps Platform key (Routes API). Required |
| `ROUTE_PLACES_FILE` | file with one `name: place` per line, the names `--from` and `--to` accept |
| `ROUTE_MAX_REQUESTS` | at most this many Google requests (default 600) ... |
| `ROUTE_LIMIT_DAYS` | ... per this many days (default 7) |
| `ROUTE_REQUESTS_PER_CALL` | at most this many Google requests per call (default 5); 1 turns quick changes off |

The limit is enforced locally because the Cloud project can't set a daily
quota. Only the times of past requests are kept, in
`$XDG_STATE_HOME/route/requests.json` (default `~/.local/state/route/`),
never their results.

Packaged as a Nix flake: `packages.default`, `overlays.default`
(`pkgs.route-cli`) and `homeManagerModules.default`, which wraps the binary
with those variables:

```nix
programs.route = {
  enable = true;
  keyFile = "/run/secrets/routes-api-key";
  placesFile = "/run/secrets/route-places";
  limit = { requests = 600; days = 7; perCall = 5; };
};
```
