"""Where an Address gets its coordinates. There is no geocoding service, so they come from here."""

# The preset Areas: city -> Area -> (lat, lng). Approximate centres, good enough for an ETA.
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


# Used for an Area that is not listed above. The middle of the city's Restaurants in the dataset.
CITY_CENTRES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9680, 77.5871),
    "Mumbai": (19.0590, 72.8782),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Pune": (18.5116, 73.8745),
    "Chennai": (13.0689, 80.2747),
}


class UnknownCityError(Exception):
    """The city is not one of the six in the dataset."""


def find_city(city: str) -> str:
    """Our own spelling of the city. Capitals and outer spaces do not matter."""
    for name in AREAS:
        if name.lower() == city.strip().lower():
            return name
    raise UnknownCityError(f"{city!r} is not one of our cities: {', '.join(AREAS)}")


def find_coordinates(city: str, area: str) -> tuple[float, float]:
    """A preset Area gives its own coordinates. Any other Area gives the city's centre."""
    city = find_city(city)
    for name, coordinates in AREAS[city].items():
        if name.lower() == area.lower():  # typed by hand, so capitals do not matter
            return coordinates
    return CITY_CENTRES[city]
