"""The MCP server at /mcp: who is calling, and a database session for each Tool call."""

import uuid
from contextlib import asynccontextmanager

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer

from app.core.database import get_session
from app.services.auth import find_customer_id

# A Tool is not a FastAPI route, so it cannot use Depends(get_session). This makes the same function
# work as "async with open_session() as session:".
open_session = asynccontextmanager(get_session)


class BearerTokenVerifier(TokenVerifier):
    """The SDK calls this for every request, before any Tool runs."""

    async def verify_token(self, token: str) -> AccessToken | None:
        """The Customer's id goes in `subject`. None gives a 401."""
        async with open_session() as session:
            customer_id = await find_customer_id(session, token)
        if customer_id is None:
            return None
        # client_id and scopes are OAuth fields that the SDK requires. Nothing here reads them.
        return AccessToken(token=token, client_id="mcp", scopes=[], subject=str(customer_id))


def get_caller_id() -> uuid.UUID:
    """The Customer whose Bearer Token came with this request. Never taken from an argument."""
    return uuid.UUID(get_access_token().subject)


mcp = MCPServer(
    "Twiggy Genie",
    instructions="Order food for the Customer whose Bearer Token is used.",
    token_verifier=BearerTokenVerifier(),
    # We are not an OAuth server, but the SDK demands an issuer_url before it accepts a verifier.
    # Without a resource_server_url, it does not advertise a login that does not exist.
    auth=AuthSettings(issuer_url="http://localhost", resource_server_url=None),
    log_level=None,  # or the SDK would change the logging of the whole app
)
