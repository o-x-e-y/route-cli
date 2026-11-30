import datetime as dt
from urllib.parse import parse_qs, urlsplit

from route.maps import maps_url, timed_maps_url
from route.times import TZ


def query(url):
    parts = urlsplit(url)
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "www.google.com", "/maps/dir/")
    return {k: v[0] for k, v in parse_qs(parts.query).items()}


def test_text_places():
    url = maps_url("Pathé Eindhoven", "Pathé Tilburg Stappegoor")
    assert url == (
        "https://www.google.com/maps/dir/?api=1&origin=Path%C3%A9+Eindhoven"
        "&destination=Path%C3%A9+Tilburg+Stappegoor&travelmode=transit"
    )


def test_lat_lng_is_normalised():
    assert query(maps_url(" 51.4416 , 5.4697", "Helmond"))["origin"] == "51.4416,5.4697"


def test_place_ids():
    q = query(
        maps_url(
            "Helmond",
            "Pathé Tilburg Stappegoor",
            destination_place_id="ChIJg2kuiFC-xkcR9d4ABWTtpnk",
        )
    )
    assert q == {
        "api": "1",
        "origin": "Helmond",
        "destination": "Pathé Tilburg Stappegoor",
        "travelmode": "transit",
        "destination_place_id": "ChIJg2kuiFC-xkcR9d4ABWTtpnk",
    }


def test_timed_arrive_by():
    moment = dt.datetime(2026, 12, 1, 18, 0, tzinfo=TZ)
    assert timed_maps_url("51.4416,5.4697", "Stationsplein, Nijmegen", moment, arrive=True) == (
        "https://www.google.com/maps/dir/51.4416%2C5.4697/"
        "Stationsplein%2C%20Nijmegen"
        "/data=!4m6!4m5!2m3!6e1!7e2!8j1796148000!3e3"
    )


def test_timed_depart_at():
    moment = dt.datetime(2026, 12, 1, 22, 26, tzinfo=TZ)
    assert timed_maps_url("Nijmegen", "Helmond", moment, arrive=False).endswith(
        "!6e0!7e2!8j1796163960!3e3"
    )


def test_timed_summer_time_is_wall_clock():
    moment = dt.datetime(2026, 7, 1, 18, 0, tzinfo=TZ)
    assert "!8j1782928800!" in timed_maps_url("Helmond", "Tilburg", moment, arrive=False)


def test_timed_slash_in_a_name_is_escaped():
    moment = dt.datetime(2026, 7, 1, 18, 0, tzinfo=TZ)
    assert "/A%2FB/" in timed_maps_url("A/B", "Helmond", moment, arrive=False)
