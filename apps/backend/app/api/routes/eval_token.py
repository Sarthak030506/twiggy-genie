"""The organisers' way in: a fresh Customer and a Bearer Token in one call. Fixed contract."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.auth import EvalTokenIn, TokenOut
from app.core.database import get_session
from app.core.rate_limit import limit_eval_tokens
from app.services import auth
from app.services.areas import UnknownCityError

router = APIRouter(prefix="/api/eval")


@router.post("/token", dependencies=[Depends(limit_eval_tokens)])
async def create_eval_token(
    body: EvalTokenIn, session: Annotated[AsyncSession, Depends(get_session)]
) -> TokenOut:
    try:
        token = await auth.create_eval_customer(
            session,
            city=body.city,
            diet=body.diet,
            allergens=body.allergens,
            budget=body.budget,
        )
    except UnknownCityError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return TokenOut(token=token)
