"""Search and menus. The filters and the response shapes come from the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.auth import Text
from app.core.auth import get_customer_id
from app.core.database import get_session
from app.services import catalogue
from app.services.catalogue import RestaurantView, SearchFilters, SearchResult

router = APIRouter(prefix="/api/restaurants")


@router.get("")
async def search_restaurants(
    filters: Annotated[SearchFilters, Query()],  # each field is one query parameter
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SearchResult:
    return await catalogue.search_restaurants(session, customer_id, filters)


@router.get("/{restaurant_id}/menu")
async def read_menu(
    restaurant_id: Text,  # Text refuses \x00, which would crash the query
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RestaurantView:
    try:
        return await catalogue.get_menu(session, customer_id, restaurant_id)
    except catalogue.UnknownRestaurantError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
