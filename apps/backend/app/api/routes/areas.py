"""The cities we serve, and suggested Areas in each. Any other Area is accepted too."""

from fastapi import APIRouter

from app.services.areas import AREAS

router = APIRouter(prefix="/api/areas")


@router.get("")
def list_areas() -> dict[str, list[str]]:
    return {city: list(areas) for city, areas in AREAS.items()}
