"""The FastAPI dependencies that turn the Authorization header into a Customer."""

import uuid
from typing import Annotated, NamedTuple

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session, open_session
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


class Caller(NamedTuple):
    customer_id: uuid.UUID
    token: str


async def get_caller(
    header: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_header)],
) -> Caller:
    """For a route that streams. FastAPI closes the session behind get_customer_id only after the
    stream ends, and this one is closed at once. Genie also needs the token itself, for /mcp."""
    async with open_session() as session:
        customer_id = await get_customer_id(header, session)
    return Caller(customer_id, header.credentials)
