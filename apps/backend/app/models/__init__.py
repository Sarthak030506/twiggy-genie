"""Every model is imported here, so `Base.metadata` knows all the tables."""

from app.models.base import Base
from app.models.catalogue import Dish, Restaurant
from app.models.customer import Address, BearerToken, Customer, Profile
from app.models.ordering import Cart, CartItem, Order, OrderItem, OrderPreview

__all__ = [
    "Address",
    "Base",
    "BearerToken",
    "Cart",
    "CartItem",
    "Customer",
    "Dish",
    "Order",
    "OrderItem",
    "OrderPreview",
    "Profile",
    "Restaurant",
]
