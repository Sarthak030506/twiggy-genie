import pytest
from httpx import AsyncClient

from app.core.rate_limit import CALLS_PER_HOUR, eval_token_limit
from scripts.seed import read_rows

# The shape in the organisers' brief.
REQUEST = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


async def read_profile(client: AsyncClient, token: str) -> dict:
    response = await client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    return response.json()


async def test_token_identifies_a_customer_with_that_profile(client: AsyncClient) -> None:
    response = await client.post("/api/eval/token", json=REQUEST)

    assert response.status_code == 200
    assert list(response.json()) == ["token"]
    assert await read_profile(client, response.json()["token"]) == {
        "address": {"city": "Bengaluru", "text": "City centre", "lat": 12.968, "lng": 77.5871},
        "diet": "veg",
        "allergens": ["peanut"],
        "budget": 500,
    }


async def test_every_intents_profile_is_accepted(client: AsyncClient) -> None:
    for intent in read_rows("intents.json"):
        response = await client.post("/api/eval/token", json=intent["profile"])
        assert response.status_code == 200, intent

        profile = await read_profile(client, response.json()["token"])
        assert profile["address"]["city"] == intent["profile"]["city"]
        assert profile["diet"] == intent["profile"]["diet"]
        assert profile["allergens"] == intent["profile"]["allergens"]
        assert profile["budget"] == intent["profile"].get("budget")


async def test_extra_field_is_ignored(client: AsyncClient) -> None:
    response = await client.post("/api/eval/token", json=REQUEST | {"name": "Asha"})

    assert response.status_code == 200


async def test_small_letter_city_is_accepted(client: AsyncClient) -> None:
    response = await client.post("/api/eval/token", json=REQUEST | {"city": "bengaluru"})

    profile = await read_profile(client, response.json()["token"])
    assert profile["address"]["city"] == "Bengaluru"


@pytest.mark.parametrize("field", ["diet", "allergens", "city"])
async def test_missing_field_gives_422(client: AsyncClient, field: str) -> None:
    body = {name: value for name, value in REQUEST.items() if name != field}

    response = await client.post("/api/eval/token", json=body)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize(
    "changes",
    [
        {"diet": "vegan"},
        {"allergens": ["peanuts"]},
        {"allergens": None},
        {"city": "Atlantis"},
        {"city": "Pune\x00"},
        {"budget": -1},
        {"budget": 2_147_483_648},  # one more than the column can hold
    ],
)
async def test_bad_value_gives_422(client: AsyncClient, changes: dict) -> None:
    response = await client.post("/api/eval/token", json=REQUEST | changes)

    assert response.status_code == 422


async def test_call_201_in_an_hour_gives_429(client: AsyncClient) -> None:
    assert (await client.post("/api/eval/token", json=REQUEST)).status_code == 200
    [ip] = eval_token_limit.calls
    eval_token_limit.calls[ip] = CALLS_PER_HOUR - 1  # as if 198 more calls had been made

    assert (await client.post("/api/eval/token", json=REQUEST)).status_code == 200
    refused = await client.post("/api/eval/token", json=REQUEST)

    assert refused.status_code == 429
    assert 0 < int(refused.headers["Retry-After"]) <= 3600
