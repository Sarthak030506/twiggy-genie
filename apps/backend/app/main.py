"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings

from app.api.routes import auth, cart, catalogue, chat, eval_token, orders, profile
from app.core.settings import get_settings
from app.mcp.tools import mcp  # from tools and not server, so that the Tools are registered

settings = get_settings()

mcp_app = mcp.streamable_http_app(
    stateless_http=True,  # no sessions, so a restart does not break a connected MCP Client
    json_response=True,  # plain JSON and not an event stream
    # A browser also sends an Origin header. None is listed, so a web page gets a 403.
    transport_security=TransportSecuritySettings(allowed_hosts=settings.mcp_allowed_hosts),
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """FastAPI does not run the startup of an app inside it, so the MCP server is started here."""
    async with mcp.session_manager.run():
        yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(auth.router)
app.include_router(cart.router)
app.include_router(catalogue.router)
app.include_router(chat.router)
app.include_router(eval_token.router)
app.include_router(orders.router)
app.include_router(profile.router)
# One route and not app.mount(), which would make it /mcp/mcp or catch every other unknown path.
app.add_route("/mcp", mcp_app, include_in_schema=False)


@app.exception_handler(Exception)
async def answer_crash(_: Request, __: Exception) -> JSONResponse:
    """For an error that nothing else caught, such as a database that is down.

    The caller gets the same shape as a 404, and none of the details. Starlette raises the error
    again after this answer, so uvicorn still writes the traceback to the log.
    """
    return JSONResponse(
        status_code=500, content={"detail": "Something went wrong on our side. Please try again."}
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
