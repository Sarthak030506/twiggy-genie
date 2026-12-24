from math import cos, hypot, radians
from statistics import mean

import pytest

from app.services.areas import (
    AREAS,
    CITY_CENTRES,
    UnknownCityError,
    find_city,
    find_coordinates,
)
from scripts.seed import read_rows

RESTAURANTS = read_rows("restaurants.json")
KM_PER_DEGREE = 111.2


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Treats the ground as flat, which is accurate enough within one city."""
    north = (a[0] - b[0]) * KM_PER_DEGREE
    east = (a[1] - b[1]) * KM_PER_DEGREE * cos(radians(a[0]))
    return hypot(north, east)


def test_the_cities_are_those_in_the_dataset() -> None:
    assert set(AREAS) == set(CITY_CENTRES) == {row["city"] for row in RESTAURANTS}


@pytest.mark.parametrize("city", AREAS)
def test_every_area_is_near_the_middle_of_its_citys_restaurants(city: str) -> None:
    in_city = [row for row in RESTAURANTS if row["city"] == city]
    middle = (mean(row["lat"] for row in in_city), mean(row["lng"] for row in in_city))

    assert distance_km(CITY_CENTRES[city], middle) < 0.1
    for area, coordinates in AREAS[city].items():
        assert distance_km(coordinates, middle) < 8, area


@pytest.mark.parametrize("city", AREAS)
def test_city_is_found_whatever_its_capitals_and_outer_spaces(city: str) -> None:
    for typed in (city, city.lower(), city.upper(), f"  {city} "):
        assert find_city(typed) == city


@pytest.mark.parametrize("city", ["Atlantis", "", "   "])
def test_city_that_is_not_ours_is_refused(city: str) -> None:
    with pytest.raises(UnknownCityError):
        find_city(city)


@pytest.mark.parametrize("area", ["Indiranagar", "indiranagar"])
def test_preset_area_gives_its_own_coordinates(area: str) -> None:
    assert find_coordinates("Bengaluru", area) == (12.9784, 77.6408)


@pytest.mark.parametrize(
    ("city", "area"),
    [
        ("Pune", "Manibag"),
        ("Mumbai", "Indiranagar"),  # preset, but in Bengaluru
    ],
)
def test_any_other_area_gives_the_city_centre(city: str, area: str) -> None:
    assert find_coordinates(city, area) == CITY_CENTRES[city]


def test_unknown_city_is_refused() -> None:
    with pytest.raises(UnknownCityError):
        find_coordinates("Atlantis", "Indiranagar")
