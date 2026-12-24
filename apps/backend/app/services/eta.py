"""Travel time from a Restaurant to an Address. There is no maps service, so it is an estimate."""

import math

EARTH_RADIUS_KM = 6371
SPEED_KM_PER_HOUR = 25


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """The straight-line distance over the Earth's surface, by the haversine formula."""
    lat1, lng1, lat2, lng2 = map(math.radians, (lat1, lng1, lat2, lng2))
    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def travel_minutes(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    """Whole minutes, rounded up."""
    return math.ceil(distance_km(lat1, lng1, lat2, lng2) / SPEED_KM_PER_HOUR * 60)
