"""Previewing the caller's Cart, and placing, reading and cancelling their Orders."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.orders import OrderRefusalOut, PlaceOrderIn
from app.core.auth import get_customer_id
from app.core.database import get_session
from app.services import orders
from app.services.guardrails import RefusedError
from app.services.orders import OrderPreviewView, OrderView, UnknownOrderError

router = APIRouter(prefix="/api")

REFUSAL = {409: {"model": OrderRefusalOut}}  # describes the refusal in /docs


def refusal_response(error: RefusedError) -> JSONResponse:
    # Not an HTTPException, which would put these fields inside "detail".
    refusal = OrderRefusalOut(
        reason_code=error.reason_code, message=error.message, order_id=error.order_id
    )
    # mode="json" turns the uuid into text. exclude_none leaves out an order_id that is not set.
    return JSONResponse(status_code=409, content=refusal.model_dump(mode="json", exclude_none=True))


@router.post("/order-previews", status_code=201, response_model=OrderPreviewView, responses=REFUSAL)
async def preview_order(
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OrderPreviewView | JSONResponse:
    try:
        return await orders.preview_order(session, customer_id)
    except RefusedError as error:
        return refusal_response(error)


@router.post("/orders", status_code=201, response_model=OrderView, responses=REFUSAL)
async def place_order(
    body: PlaceOrderIn,
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OrderView | JSONResponse:
    try:
        return await orders.place_order(
            session, customer_id, body.confirmation_id, body.acknowledge_high_value
        )
    except RefusedError as error:
        return refusal_response(error)


@router.get("/orders/{order_id}")
async def read_order(
    order_id: str,
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OrderView:
    try:
        return await orders.get_order(session, customer_id, order_id)
    except UnknownOrderError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None


@router.post("/orders/{order_id}/cancel", response_model=OrderView, responses=REFUSAL)
async def cancel_order(
    order_id: str,
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OrderView | JSONResponse:
    try:
        return await orders.cancel_order(session, customer_id, order_id)
    except UnknownOrderError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except RefusedError as error:
        return refusal_response(error)
