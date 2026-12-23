"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.routes import areas, auth
from app.core.settings import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name)
app.include_router(auth.router)
app.include_router(areas.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
