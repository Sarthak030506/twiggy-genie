"""The FastAPI dependency that turns the Authorization header into a Customer."""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.services.auth import find_customer_id

# Reads "Authorization: Bearer <token>". With auto_error=False, a missing or malformed header gives
# None, so every kind of bad token gets the same 401 below.
bearer_header = HTTPBearer(auto_error=False)


async def get_customer_id(
    header: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_header)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> uuid.UUID:
    customer_id = await find_customer_id(session, header.credentials) if header else None
    if customer_id is None:
        raise HTTPException(
            status_code=401,
            detail="Missing, unknown or expired Bearer Token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return customer_id
