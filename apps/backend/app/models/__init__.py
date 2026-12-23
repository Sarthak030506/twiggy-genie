"""Every model is imported here, so `Base.metadata` knows all the tables."""

from app.models.base import Base
from app.models.catalogue import Dish, Restaurant
from app.models.customer import Address, BearerToken, Customer, Profile

__all__ = ["Address", "Base", "BearerToken", "Customer", "Dish", "Profile", "Restaurant"]
