"""Previewing the caller's Cart, and placing, reading, following and cancelling their Orders."""

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.orders import OrderRefusalOut, PlaceOrderIn
from app.core.auth import Caller, get_caller, get_customer_id
from app.core.database import get_session, open_session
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


@router.get("/orders")
async def list_orders(
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[OrderView]:
    """Every Order on the way, the newest first. If none is, only the latest Order."""
    return await orders.track_orders(session, customer_id)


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


async def check_order(order_id: str, caller: Annotated[Caller, Depends(get_caller)]) -> uuid.UUID:
    """Gives the Customer's id. A dependency, so that a 401 or 404 is sent before the stream starts.

    Its session, like the one of get_caller, is closed again before then.
    """
    try:
        async with open_session() as session:
            await orders.get_order(session, caller.customer_id, order_id)
    except UnknownOrderError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    return caller.customer_id


# FastAPI stops the loop in follow_order when the caller leaves. See chat.py for the rest of what
# EventSourceResponse does.
@router.get("/orders/{order_id}/events", response_class=EventSourceResponse)
async def follow_order(
    order_id: str, customer_id: Annotated[uuid.UUID, Depends(check_order)]
) -> AsyncIterator[ServerSentEvent]:
    """Sends the Order now and after each change of its Order Status, until it has ended."""
    async for order in orders.follow_order(customer_id, order_id):
        yield ServerSentEvent(event="order", data=order)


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
