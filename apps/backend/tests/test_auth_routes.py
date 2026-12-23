from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BearerToken

SIGNUP = {
    "email": "asha@example.com",
    "password": "correct horse",
    "address": {"city": "Bengaluru", "area": "Indiranagar", "street": "Flat 4, 12th Main"},
    "diet": "veg",
    "allergens": ["peanut"],
    "budget": 500,
}
LOGIN = {"email": SIGNUP["email"], "password": SIGNUP["password"]}


async def sign_up(client: AsyncClient, **changes) -> dict[str, str]:
    """Signs up and returns the headers that identify the new Customer."""
    response = await client.post("/api/auth/signup", json=SIGNUP | changes)
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def test_signup_login_and_logout(client: AsyncClient) -> None:
    signup_headers = await sign_up(client)

    response = await client.post("/api/auth/login", json=LOGIN)
    assert response.status_code == 200
    login_headers = {"Authorization": f"Bearer {response.json()['token']}"}

    assert (await client.post("/api/auth/logout", headers=login_headers)).status_code == 204
    # The logged-out token is refused, and the one from signup still works.
    assert (await client.post("/api/auth/logout", headers=login_headers)).status_code == 401
    assert (await client.post("/api/auth/logout", headers=signup_headers)).status_code == 204


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer"},
        {"Authorization": "Basic abc"},
        {"Authorization": "a-token-with-no-scheme"},
        {"Authorization": "Bearer made-up"},
    ],
)
async def test_missing_malformed_or_unknown_token_gives_401(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.post("/api/auth/logout", headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_expired_token_gives_401(client: AsyncClient, session: AsyncSession) -> None:
    headers = await sign_up(client)
    await session.execute(
        update(BearerToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await session.commit()

    assert (await client.post("/api/auth/logout", headers=headers)).status_code == 401


async def test_failed_login_gives_one_message(client: AsyncClient) -> None:
    await sign_up(client)

    wrong_email = await client.post("/api/auth/login", json=LOGIN | {"email": "ravi@example.com"})
    wrong_password = await client.post("/api/auth/login", json=LOGIN | {"password": "wrong"})

    assert wrong_email.status_code == wrong_password.status_code == 401
    assert wrong_email.json() == wrong_password.json()


async def test_spaces_around_the_email_are_ignored(client: AsyncClient) -> None:
    await sign_up(client, email=" asha@example.com ")

    response = await client.post("/api/auth/login", json=LOGIN | {"email": " asha@example.com "})

    assert response.status_code == 200


async def test_login_with_a_nul_character_gives_422(client: AsyncClient) -> None:
    response = await client.post("/api/auth/login", json=LOGIN | {"email": "asha\x00@example.com"})

    assert response.status_code == 422


async def test_repeated_email_gives_409(client: AsyncClient) -> None:
    await sign_up(client)

    response = await client.post("/api/auth/signup", json=SIGNUP | {"email": "Asha@Example.com"})

    assert response.status_code == 409


@pytest.mark.parametrize(
    "changes",
    [
        {"alergens": ["peanut"]},  # misspelt, alongside the correct field
        {"password": "7 chars"},
        {"diet": "vegan"},
        {"allergens": ["peanuts"]},
        {"address": SIGNUP["address"] | {"city": "Atlantis"}},
        {"address": SIGNUP["address"] | {"area": "  "}},
        {"address": SIGNUP["address"] | {"lat": 12.9}},  # coordinates are never accepted
        {"address": SIGNUP["address"] | {"street": "   "}},
        {"address": SIGNUP["address"] | {"street": "Flat\x00 4"}},
        {"budget": 2_147_483_648},  # one more than the column can hold
    ],
)
async def test_signup_with_a_bad_value_gives_422(client: AsyncClient, changes: dict) -> None:
    response = await client.post("/api/auth/signup", json=SIGNUP | changes)

    assert response.status_code == 422


async def test_signup_without_allergens_gives_422(client: AsyncClient) -> None:
    body = {field: value for field, value in SIGNUP.items() if field != "allergens"}

    response = await client.post("/api/auth/signup", json=body)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "allergens"]


async def test_an_area_that_is_not_preset_is_accepted(client: AsyncClient) -> None:
    address = {"city": "Pune", "area": "Manibag", "street": "Flat 1"}
    headers = await sign_up(client, address=address)

    profile = (await client.get("/api/profile", headers=headers)).json()

    assert profile["address"]["text"] == "Flat 1, Manibag"
    assert (profile["address"]["lat"], profile["address"]["lng"]) == (18.5116, 73.8745)


async def test_areas_are_listed_by_city(client: AsyncClient) -> None:
    response = await client.get("/api/areas")

    assert response.status_code == 200
    assert len(response.json()) == 6
    assert "Indiranagar" in response.json()["Bengaluru"]
