"""The Areas a Customer can choose from when signing up."""

from fastapi import APIRouter

from app.services.areas import AREAS

router = APIRouter(prefix="/api/areas")


@router.get("")
def list_areas() -> dict[str, list[str]]:
    return {city: list(areas) for city, areas in AREAS.items()}
