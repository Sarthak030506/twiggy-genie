import uuid

import pytest
from httpx import AsyncClient

from tests.test_auth_routes import SIGNUP, sign_up

ASHA_PROFILE = {
    "address": {
        "city": "Bengaluru",
        "text": "Flat 4, 12th Main, Indiranagar",
        "lat": 12.9784,
        "lng": 77.6408,
    },
    "diet": "veg",
    "allergens": ["peanut"],
    "budget": 500,
}


async def test_each_customer_sees_and_changes_only_their_own_profile(client: AsyncClient) -> None:
    asha = await sign_up(client)
    ravi = await sign_up(client, email="ravi@example.com", diet="nonveg", allergens=[], budget=None)
    ravi_profile = ASHA_PROFILE | {"diet": "nonveg", "allergens": [], "budget": None}

    assert (await client.get("/api/profile", headers=asha)).json() == ASHA_PROFILE
    assert (await client.get("/api/profile", headers=ravi)).json() == ravi_profile

    response = await client.patch("/api/profile", headers=asha, json={"diet": "jain"})

    assert response.status_code == 200
    assert response.json() == ASHA_PROFILE | {"diet": "jain"}
    assert (await client.get("/api/profile", headers=asha)).json() == response.json()
    assert (await client.get("/api/profile", headers=ravi)).json() == ravi_profile


async def test_changed_address_is_returned(client: AsyncClient) -> None:
    headers = await sign_up(client)
    address = {"city": "Mumbai", "area": "Powai", "street": "Flat 9, Lake Road"}

    response = await client.patch("/api/profile", headers=headers, json={"address": address})

    assert response.json() == ASHA_PROFILE | {
        "address": {
            "city": "Mumbai",
            "text": "Flat 9, Lake Road, Powai",
            "lat": 19.1176,
            "lng": 72.9060,
        }
    }


async def test_null_budget_clears_it_and_a_missing_one_does_not(client: AsyncClient) -> None:
    headers = await sign_up(client)

    without_budget = await client.patch("/api/profile", headers=headers, json={"allergens": []})
    with_null = await client.patch("/api/profile", headers=headers, json={"budget": None})

    assert without_budget.json()["budget"] == 500
    assert with_null.json()["budget"] is None


async def test_largest_budget_is_saved(client: AsyncClient) -> None:
    headers = await sign_up(client)

    response = await client.patch("/api/profile", headers=headers, json={"budget": 2_147_483_647})

    assert response.json()["budget"] == 2_147_483_647


async def test_no_token_gives_401(client: AsyncClient) -> None:
    assert (await client.get("/api/profile")).status_code == 401
    assert (await client.patch("/api/profile", json={"diet": "jain"})).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"diet": "jain", "customer_id": str(uuid.uuid4())},
        {"alergens": ["dairy"]},
        {"diet": None},
        {"allergens": None},
        {"address": None},
        {"address": {"street": "Flat 9"}},  # an Address must be sent whole
        {"address": SIGNUP["address"] | {"area": "Powai"}},  # an Area in Mumbai
        {"address": SIGNUP["address"] | {"street": ""}},
        {"address": SIGNUP["address"] | {"street": "Flat\x00 4"}},
        {"budget": -1},
        {"budget": 2_147_483_648},  # one more than the column can hold
    ],
)
async def test_bad_update_gives_422_and_changes_nothing(client: AsyncClient, body: dict) -> None:
    headers = await sign_up(client)

    response = await client.patch("/api/profile", headers=headers, json=body)

    assert response.status_code == 422
    assert (await client.get("/api/profile", headers=headers)).json() == ASHA_PROFILE
