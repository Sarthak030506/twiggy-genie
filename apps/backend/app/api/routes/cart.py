"""Reading and changing the caller's own Cart."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.auth import Text
from app.api.schemas.cart import CartItemIn, RefusalOut
from app.core.auth import get_customer_id
from app.core.database import get_session
from app.services import cart
from app.services.cart import CartView
from app.services.guardrails import RefusedError

router = APIRouter(prefix="/api/cart")


@router.get("")
async def read_cart(
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CartView:
    return await cart.view_cart(session, customer_id)


# response_model and responses describe the two answers in /docs.
@router.put("/items/{dish_id}", response_model=CartView, responses={409: {"model": RefusalOut}})
async def set_cart_item(
    dish_id: Text,  # Text refuses \x00, which would crash the query
    body: CartItemIn,
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CartView | JSONResponse:
    try:
        return await cart.set_cart_item(
            session, customer_id, dish_id, body.quantity, body.replace_cart
        )
    except cart.UnknownDishError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except RefusedError as error:
        # Not an HTTPException, which would put these two fields inside "detail".
        refusal = RefusalOut(reason_code=error.reason_code, message=error.message)
        return JSONResponse(status_code=409, content=refusal.model_dump())
