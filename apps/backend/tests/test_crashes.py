"""An error that nobody expected must give clean JSON, and never its own text."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.database import get_session


async def test_a_crash_in_a_route_gives_json_without_details(
    started_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def crash() -> None:
        raise ConnectionRefusedError("a detail that must stay on the server")

    monkeypatch.setitem(started_app.dependency_overrides, get_session, crash)
    # Starlette answers and then raises the error again, for the log. This setting gives the test
    # the answer, as a real caller gets it.
    transport = ASGITransport(started_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/cart", headers={"Authorization": "Bearer any-token"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Something went wrong on our side. Please try again."}
