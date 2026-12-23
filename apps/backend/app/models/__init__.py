"""Every model is imported here, so `Base.metadata` knows all the tables."""

from app.models.base import Base
from app.models.catalogue import Dish, Restaurant

__all__ = ["Base", "Dish", "Restaurant"]
