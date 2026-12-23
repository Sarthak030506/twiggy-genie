"""Reading and updating the caller's own Profile."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.profile import AddressOut, ProfileOut, ProfileUpdateIn
from app.core.auth import get_customer_id
from app.core.database import get_session
from app.models import Address, Profile
from app.services import profile as profile_service
from app.services.areas import UnknownCityError

router = APIRouter(prefix="/api/profile")


def to_response(profile: Profile, address: Address) -> ProfileOut:
    return ProfileOut(
        address=AddressOut.model_validate(address),
        diet=profile.diet,
        allergens=profile.allergens,
        budget=profile.budget,
    )


@router.get("")
async def read_profile(
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProfileOut:
    profile, address = await profile_service.get_profile(session, customer_id)
    return to_response(profile, address)


@router.patch("")
async def change_profile(
    body: ProfileUpdateIn,
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProfileOut:
    # exclude_unset drops the fields that were not sent, so a missing Budget does not clear it.
    changes = body.model_dump(exclude_unset=True)
    try:
        profile, address = await profile_service.update_profile(session, customer_id, changes)
    except UnknownCityError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return to_response(profile, address)
