"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.routes import auth, cart, catalogue, eval_token, orders, profile
from app.core.settings import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name)
app.include_router(auth.router)
app.include_router(cart.router)
app.include_router(catalogue.router)
app.include_router(eval_token.router)
app.include_router(orders.router)
app.include_router(profile.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
