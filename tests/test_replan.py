import json

import pytest
from test_trips import ARRIVE, DEPART, NOW, run

from route import cli
from route.errors import RouteError

STATION = {"name": "Groningen", "location": {"latLng": {"latitude": 53.2105, "longitude": 6.5641}}}
BUS_STATION = {
    "name": "Groningen, Hoofdstation",
    "location": {"latLng": {"latitude": 53.2111, "longitude": 6.5655}},
}
ZWOLLE = {"name": "Zwolle", "location": {"latLng": {"latitude": 52.5048, "longitude": 6.0919}}}
ZERNIKE = {
    "name": "Groningen, Zernike",
    "location": {"latLng": {"latitude": 53.2445, "longitude": 6.5325}},
}
FAR = {
    "name": "Groningen, Europapark",
    "location": {"latLng": {"latitude": 53.2045, "longitude": 6.5853}},
}


def ride(line, vehicle, start, end, depart, arrive):
    return {
        "travelMode": "TRANSIT",
        "transitDetails": {
            "stopDetails": {
                "departureStop": start,
                "arrivalStop": end,
                "departureTime": f"2026-11-14T{depart}:00Z",
                "arrivalTime": f"2026-11-14T{arrive}:00Z",
            },
            "transitLine": {"nameShort": line, "vehicle": {"type": vehicle}},
        },
    }


def walk(seconds):
    return {"travelMode": "WALK", "staticDuration": f"{seconds}s"}


def response(*routes):
    return {"routes": [{"legs": [{"steps": list(steps)}]} for steps in routes]}


TRAIN = ride("Intercity", "RAIL", ZWOLLE, STATION, "09:00", "10:00")
BUS = ride("15", "BUS", BUS_STATION, ZERNIKE, "10:18", "10:35")
GOOGLE = response([TRAIN, walk(360), BUS, walk(120)])
ARGS = ["--from", "Zwolle", "--to", "Zernikeplein"]


def times(result):
    return [(o["depart"][11:16], o["arrive"][11:16]) for o in result["options"]]


def test_a_bus_leaving_within_googles_walk_is_found(capsys):
    later = response(
        [walk(0), ride("15", "BUS", BUS_STATION, ZERNIKE, "10:03", "10:20"), walk(120)]
    )
    sent = []
    answers = [GOOGLE, later]

    def fetch(body):
        sent.append(body)
        return answers[len(sent) - 1] if len(sent) <= len(answers) else {}

    assert cli.main([*ARGS, "--depart", "2026-11-14 09:55", "--json"], fetch=fetch, now=NOW) == 0
    result = json.loads(capsys.readouterr().out)
    assert len(sent) == 2
    assert sent[1]["origin"] == {"location": BUS_STATION["location"]}
    assert sent[1]["destination"] == {"address": "Zernikeplein"}
    assert sent[1]["departureTime"] == "2026-11-14T11:02:00+01:00"
    assert times(result) == [("10:00", "11:22"), ("10:00", "11:37")]
    quick = result["options"][0]
    assert quick["legs"][1] == {
        "mode": "walk",
        "from": "Groningen",
        "to": "Groningen, Hoofdstation",
        "depart": "2026-11-14T11:00:00+01:00",
        "arrive": "2026-11-14T11:03:00+01:00",
        "duration_min": 3,
        "google_walk_min": 6,
    }
    assert (quick["legs"][2]["wait_min"], quick["tightest_transfer_min"]) == (0, 0)
    assert quick["quick_change"] is True
    assert "google_walk_min" not in result["options"][1]["legs"][1]
    assert "quick_change" not in result["options"][1]
    assert result["quick_changes"] == {"found": 1, "planned": 1, "left_out": 0}


def test_a_train_arriving_within_googles_walk_is_found(capsys):
    later = response([ride("Intercity", "RAIL", ZWOLLE, STATION, "09:14", "10:14"), walk(0)])
    sent = []
    answers = [GOOGLE, later]

    def fetch(body):
        sent.append(body)
        return answers[len(sent) - 1] if len(sent) <= len(answers) else {}

    assert cli.main([*ARGS, "--arrive", "2026-11-14 11:40", "--json"], fetch=fetch, now=NOW) == 0
    result = json.loads(capsys.readouterr().out)
    assert len(sent) == 2
    assert sent[1]["origin"] == {"address": "Zwolle"}
    assert sent[1]["destination"] == {"location": STATION["location"]}
    assert sent[1]["arrivalTime"] == "2026-11-14T11:16:00+01:00"
    assert times(result) == [("10:00", "11:37"), ("10:14", "11:37")]
    quick = result["options"][1]
    assert quick["legs"][1]["duration_min"] == 4
    assert quick["legs"][1]["google_walk_min"] == 6


def test_a_cut_walk_shows_googles_minutes(capsys):
    later = response([ride("15", "BUS", BUS_STATION, ZERNIKE, "10:03", "10:20")])
    answers = [GOOGLE, later]
    assert (
        cli.main(
            [*ARGS, "--depart", "2026-11-14 09:55"],
            fetch=lambda body: answers.pop(0) if answers else {},
            now=NOW,
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "   11:00-11:03  walk 3 min to Groningen, Hoofdstation (Google: 6 min)" in out
    assert "   11:00-11:06  walk 6 min to Groningen, Hoofdstation\n" in out


def requests(capsys, first, *flags):
    """The request bodies sent, and the output."""
    sent = []

    def fetch(body):
        sent.append(body)
        return first if len(sent) == 1 else {}

    assert cli.main([*ARGS, "--depart", "2026-11-14 09:55", *flags], fetch=fetch, now=NOW) == 0
    return sent, capsys.readouterr().out


def test_changes_not_worth_a_request(capsys):
    short_walk = [TRAIN, walk(120), BUS]
    far = [TRAIN, walk(360), ride("3", "BUS", FAR, ZERNIKE, "10:18", "10:35")]
    no_room = [TRAIN, walk(110), ride("15", "BUS", BUS_STATION, ZERNIKE, "10:02", "10:19")]
    no_change = [TRAIN, walk(600)]
    sent, out = requests(capsys, response(short_walk, far, no_room, no_change), "--json")
    assert len(sent) == 1
    assert json.loads(out)["quick_changes"] == {"found": 0, "planned": 0, "left_out": 0}


def test_one_request_per_stop_and_moment(capsys):
    other_platform = {
        **BUS_STATION,
        "location": {"latLng": {"latitude": 53.2112, "longitude": 6.5659}},
    }
    bus_5 = ride("5", "BUS", other_platform, ZERNIKE, "10:20", "10:40")
    sent, _ = requests(capsys, response([TRAIN, walk(360), BUS], [TRAIN, walk(400), bus_5]))
    assert len(sent) == 2


EIGHT_CHANGES = response(
    *[
        [
            ride("Intercity", "RAIL", ZWOLLE, STATION, "09:00", f"10:{m:02}"),
            walk(360),
            ride("15", "BUS", BUS_STATION, ZERNIKE, "10:40", "10:55"),
        ]
        for m in range(8)
    ]
)


def test_at_most_five_requests_by_default(capsys):
    sent, out = requests(capsys, EIGHT_CHANGES, "--json")
    assert len(sent) == 5
    assert [b["departureTime"][11:16] for b in sent[1:]] == ["11:02", "11:03", "11:04", "11:05"]
    assert json.loads(out)["quick_changes"] == {"found": 8, "planned": 4, "left_out": 4}


def test_requests_per_call_is_set_from_the_environment(capsys, monkeypatch):
    monkeypatch.setenv("ROUTE_REQUESTS_PER_CALL", "3")
    sent, out = requests(capsys, EIGHT_CHANGES)
    assert len(sent) == 3
    assert (
        "quick changes: 2 of 8 planned again, the rest left out by $ROUTE_REQUESTS_PER_CALL"
    ) in out


def test_one_request_per_call_plans_no_changes(capsys, monkeypatch):
    monkeypatch.setenv("ROUTE_REQUESTS_PER_CALL", "1")
    sent, out = requests(capsys, EIGHT_CHANGES, "--json")
    assert len(sent) == 1
    assert json.loads(out)["quick_changes"] == {"found": 8, "planned": 0, "left_out": 8}


@pytest.mark.parametrize("value", ["0", "five"])
def test_a_bad_requests_per_call_sends_nothing(capsys, monkeypatch, value):
    monkeypatch.setenv("ROUTE_REQUESTS_PER_CALL", value)
    sent = []
    assert cli.main([*ARGS, "--depart", "2026-11-14 09:55"], fetch=sent.append, now=NOW) == 1
    assert sent == []
    assert "ROUTE_REQUESTS_PER_CALL" in capsys.readouterr().err


def test_a_failed_replan_keeps_the_first_answer(capsys):
    def fetch(body):
        if "address" in body["origin"]:
            return GOOGLE
        raise RouteError("local limit reached")

    assert cli.main([*ARGS, "--depart", "2026-11-14 09:55", "--json"], fetch=fetch, now=NOW) == 0
    result = json.loads(capsys.readouterr().out)
    assert times(result) == [("10:00", "11:37")]
    assert result["quick_changes"] == {
        "found": 1,
        "planned": 0,
        "left_out": 1,
        "error": "local limit reached",
    }
    assert cli.main([*ARGS, "--depart", "2026-11-14 09:55"], fetch=fetch, now=NOW) == 0
    assert (
        "quick changes: 0 of 1 planned again, then: local limit reached" in capsys.readouterr().out
    )


def test_replans_from_recorded_changes(capsys):
    """Tilburg train to bus 1 (5 min walk) and the 's-Hertogenbosch platform
    change (4 min). Arriving, the three bus platforms at Tilburg Centraal
    Station share one name and one request."""
    *_, depart = run(capsys, "eindhoven-stappegoor-depart", DEPART)
    assert [
        (round(b["origin"]["location"]["latLng"]["latitude"], 5), b["departureTime"][11:16])
        for b in depart[1:]
    ] == [(51.69152, "16:08"), (51.56063, "16:22"), (51.56063, "16:28"), (51.56063, "16:37")]
    *_, arrive = run(capsys, "stappegoor-helmond-arrive", ARRIVE)
    assert [b["arrivalTime"][11:16] for b in arrive[1:]] == ["23:17", "22:53", "22:37", "22:23"]
