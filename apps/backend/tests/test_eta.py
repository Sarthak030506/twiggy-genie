import pytest

from app.services.areas import CITY_CENTRES
from app.services.eta import distance_km, travel_minutes

BENGALURU = CITY_CENTRES["Bengaluru"]
R001 = (13.04221, 77.61355)
R007 = (12.92857, 77.59342)


def test_one_degree_of_latitude_is_about_111_km() -> None:
    assert distance_km(12.0, 77.0, 13.0, 77.0) == pytest.approx(111.2, abs=0.1)


def test_same_point_takes_no_time() -> None:
    assert travel_minutes(*BENGALURU, *BENGALURU) == 0


@pytest.mark.parametrize(("restaurant", "minutes"), [(R001, 21), (R007, 11)])
def test_travel_time_from_the_centre_of_bengaluru(
    restaurant: tuple[float, float], minutes: int
) -> None:
    assert travel_minutes(*restaurant, *BENGALURU) == minutes


def test_part_of_a_minute_is_rounded_up() -> None:
    # About 0.11 km, which takes about 0.27 of a minute.
    assert travel_minutes(12.0, 77.0, 12.001, 77.0) == 1


def test_both_directions_take_the_same_time() -> None:
    assert travel_minutes(*BENGALURU, *R001) == travel_minutes(*R001, *BENGALURU)
