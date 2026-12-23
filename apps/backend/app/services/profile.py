"""Reading and updating a Customer's Profile."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Address, Profile
from app.services.auth import build_address


async def get_profile(session: AsyncSession, customer_id: uuid.UUID) -> tuple[Profile, Address]:
    """The Profile and its current Address. Signup saves both, so every Customer has them."""
    profile = await session.get_one(Profile, customer_id)
    address = await session.get_one(Address, profile.address_id)
    return profile, address


async def update_profile(
    session: AsyncSession, customer_id: uuid.UUID, changes: dict[str, Any]
) -> tuple[Profile, Address]:
    """`changes` holds only what the Customer sent: any of diet, allergens, budget and address."""
    profile, address = await get_profile(session, customer_id)

    if "address" in changes:
        # A new row, never an edit: past Orders still point to the old Address (ADR 0002).
        address = build_address(customer_id, **changes["address"])
        session.add(address)
        await session.flush()  # the Address row must exist before the Profile points to it
        profile.address_id = address.id

    for field in ("diet", "allergens", "budget"):
        if field in changes:
            setattr(profile, field, changes[field])

    await session.commit()
    return profile, address
