from math import cos, hypot, radians
from statistics import mean

import pytest

from app.services.areas import AREAS, UnknownAreaError, find_coordinates
from scripts.seed import read_rows

RESTAURANTS = read_rows("restaurants.json")
KM_PER_DEGREE = 111.2


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Treats the ground as flat, which is accurate enough within one city."""
    north = (a[0] - b[0]) * KM_PER_DEGREE
    east = (a[1] - b[1]) * KM_PER_DEGREE * cos(radians(a[0]))
    return hypot(north, east)


def test_the_cities_are_those_in_the_dataset() -> None:
    assert set(AREAS) == {row["city"] for row in RESTAURANTS}


@pytest.mark.parametrize("city", AREAS)
def test_every_area_is_near_the_middle_of_its_citys_restaurants(city: str) -> None:
    in_city = [row for row in RESTAURANTS if row["city"] == city]
    middle = (mean(row["lat"] for row in in_city), mean(row["lng"] for row in in_city))

    for area, coordinates in AREAS[city].items():
        assert distance_km(coordinates, middle) < 8, area


def test_city_and_area_give_coordinates() -> None:
    assert find_coordinates("Bengaluru", "Indiranagar") == (12.9784, 77.6408)


@pytest.mark.parametrize(
    ("city", "area"),
    [
        ("Atlantis", "Indiranagar"),
        ("Mumbai", "Indiranagar"),  # a real Area, but in Bengaluru
    ],
)
def test_unknown_city_or_area_is_refused(city: str, area: str) -> None:
    with pytest.raises(UnknownAreaError):
        find_coordinates(city, area)
