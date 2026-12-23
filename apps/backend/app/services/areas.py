"""The preset Areas. There is no geocoding service, so an Address gets its coordinates from here."""

# City -> Area -> (lat, lng). Approximate neighbourhood centres, good enough for an ETA.
AREAS: dict[str, dict[str, tuple[float, float]]] = {
    "Bengaluru": {
        "Indiranagar": (12.9784, 77.6408),
        "Koramangala": (12.9352, 77.6245),
        "Jayanagar": (12.9299, 77.5826),
        "Malleshwaram": (13.0031, 77.5643),
    },
    "Mumbai": {
        "Bandra West": (19.0596, 72.8295),
        "Andheri East": (19.1155, 72.8727),
        "Dadar": (19.0178, 72.8478),
        "Powai": (19.1176, 72.9060),
    },
    "Delhi": {
        "Connaught Place": (28.6315, 77.2167),
        "Karol Bagh": (28.6514, 77.1907),
        "Lajpat Nagar": (28.5677, 77.2433),
        "Civil Lines": (28.6814, 77.2226),
    },
    "Hyderabad": {
        "Banjara Hills": (17.4156, 78.4347),
        "Himayatnagar": (17.4000, 78.4867),
        "Secunderabad": (17.4399, 78.4983),
        "Charminar": (17.3616, 78.4747),
    },
    "Pune": {
        "Shivajinagar": (18.5308, 73.8475),
        "Koregaon Park": (18.5362, 73.8940),
        "Kothrud": (18.5074, 73.8077),
        "Camp": (18.5150, 73.8780),
    },
    "Chennai": {
        "T. Nagar": (13.0418, 80.2341),
        "Anna Nagar": (13.0850, 80.2101),
        "Mylapore": (13.0368, 80.2676),
        "Egmore": (13.0732, 80.2609),
    },
}


class UnknownAreaError(Exception):
    """The city is not one of ours, or the Area is not in that city."""


def find_coordinates(city: str, area: str) -> tuple[float, float]:
    try:
        return AREAS[city][area]
    except KeyError:
        raise UnknownAreaError(f"{area!r} is not an Area in {city!r}") from None
