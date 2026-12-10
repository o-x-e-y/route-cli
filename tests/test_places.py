import pytest

from route.errors import RouteError
from route.places import lookup, read_places, waypoint


def test_free_text_is_an_address():
    assert waypoint(" Pathé Tilburg Stappegoor ") == {"address": "Pathé Tilburg Stappegoor"}


@pytest.mark.parametrize("text", ["51.4416,5.4697", "51.4416, 5.4697", " 51.4416 ,5.4697 "])
def test_lat_lng(text):
    assert waypoint(text) == {"location": {"latLng": {"latitude": 51.4416, "longitude": 5.4697}}}


def test_negative_coordinates():
    assert waypoint("-33.9,-70.1")["location"]["latLng"] == {"latitude": -33.9, "longitude": -70.1}


def test_address_with_a_comma_stays_an_address():
    assert waypoint("Stationsplein 1, Helmond") == {"address": "Stationsplein 1, Helmond"}


def test_out_of_range():
    with pytest.raises(RouteError, match="valid lat,lng"):
        waypoint("91,5")


def test_empty():
    with pytest.raises(RouteError):
        waypoint("  ")


def test_read_places(tmp_path):
    path = tmp_path / "places"
    path.write_text(
        "# near the station\n"
        "\n"
        "bus-stop: 53.2194,6.5665\n"
        'office: "Stationsplein 1, 9726 AE Groningen"\n'
        "  dentist :  'Vismarkt 2, Groningen'  \n"
        "museum: Museumstraat 1: Amsterdam\n"
    )
    assert read_places(path) == [
        ("bus-stop", "53.2194,6.5665"),
        ("office", "Stationsplein 1, 9726 AE Groningen"),
        ("dentist", "Vismarkt 2, Groningen"),
        ("museum", "Museumstraat 1: Amsterdam"),
    ]


def test_no_places_file():
    assert read_places(None) == []


def test_missing_places_file_is_an_error(tmp_path):
    with pytest.raises(RouteError, match=r"cannot read the places file .*ROUTE_PLACES_FILE"):
        read_places(tmp_path / "absent")


@pytest.mark.parametrize("line", ["53.2194,6.5665", "bus-stop:", ": 53.2194,6.5665", 'office: ""'])
def test_bad_place_line(tmp_path, line):
    path = tmp_path / "places"
    path.write_text(f"# first\n{line}\n")
    with pytest.raises(RouteError, match="line 2: expected 'name: place'"):
        read_places(path)


NAMED = [("bus-stop", "53.2194,6.5665"), ("Groningen", "Station Groningen")]


def test_lookup_ignores_case_and_spaces():
    assert lookup(" BUS-STOP ", NAMED) == "53.2194,6.5665"


def test_name_wins_over_the_town():
    assert lookup("groningen", NAMED) == "Station Groningen"


def test_unknown_name_is_free_text():
    assert lookup("Pathé Tuschinski", NAMED) == "Pathé Tuschinski"
