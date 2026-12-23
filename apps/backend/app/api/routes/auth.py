"""Signup, login and logout."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.auth import LoginIn, SignupIn, TokenOut
from app.core.auth import bearer_header, get_customer_id
from app.core.database import get_session
from app.services import auth
from app.services.areas import UnknownAreaError

router = APIRouter(prefix="/api/auth")


@router.post("/signup", status_code=201)
async def signup(
    body: SignupIn, session: Annotated[AsyncSession, Depends(get_session)]
) -> TokenOut:
    try:
        token = await auth.sign_up(
            session,
            email=body.email,
            password=body.password,
            city=body.address.city,
            area=body.address.area,
            street=body.address.street,
            diet=body.diet,
            allergens=body.allergens,
            budget=body.budget,
        )
    except auth.EmailTakenError:
        raise HTTPException(status_code=409, detail="This email is already in use") from None
    except UnknownAreaError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return TokenOut(token=token)


@router.post("/login")
async def login(body: LoginIn, session: Annotated[AsyncSession, Depends(get_session)]) -> TokenOut:
    try:
        token = await auth.log_in(session, body.email, body.password)
    except auth.LoginFailedError:
        raise HTTPException(status_code=401, detail="Wrong email or password") from None
    return TokenOut(token=token)


# get_customer_id runs first and gives 401 for a bad token, so the header below is always present.
@router.post("/logout", status_code=204, dependencies=[Depends(get_customer_id)])
async def logout(
    header: Annotated[HTTPAuthorizationCredentials, Depends(bearer_header)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    await auth.log_out(session, header.credentials)
