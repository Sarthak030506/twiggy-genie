import uuid

import pytest
from httpx import AsyncClient

from tests.test_auth_routes import sign_up

# sign_up() makes a veg Customer with a peanut Allergen, in Indiranagar, Bengaluru.
EMPTY = {
    "restaurant_id": None,
    "restaurant_name": None,
    "items": [],
    "total": 0,
    "eta_minutes": None,
}


async def put(client: AsyncClient, headers: dict, dish_id: str, **body):
    return await client.put(f"/api/cart/items/{dish_id}", headers=headers, json=body)


async def test_add_change_read_and_remove(client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    assert (await client.get("/api/cart", headers=headers)).json() == EMPTY

    added = await put(client, headers, "D0001", quantity=1)
    changed = await put(client, headers, "D0001", quantity=2)

    assert (added.status_code, added.json()["total"]) == (200, 343)
    assert changed.json() == {
        "restaurant_id": "R001",
        "restaurant_name": "Chaat Hub 1",
        "items": [
            {
                "dish_id": "D0001",
                "name": "Mysore Masala Dosa",
                "unit_price": 343,
                "quantity": 2,
                "reason_code": None,
            }
        ],
        "total": 686,
        "eta_minutes": 29,  # 10 to cook, 19 to ride
    }
    assert (await client.get("/api/cart", headers=headers)).json() == changed.json()
    assert (await put(client, headers, "D0001", quantity=0)).json() == EMPTY


async def test_blocked_dish_gives_409_with_its_reason_code(
    client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)

    response = await put(client, headers, "D0010", quantity=1)  # Lemon Rice, with peanut

    assert response.status_code == 409
    assert response.json() == {
        "reason_code": "ALLERGEN_BLOCKED",
        "message": "This Dish contains an Allergen on your Profile.",
    }
    assert (await client.get("/api/cart", headers=headers)).json() == EMPTY


async def test_second_restaurant_gives_409_unless_the_cart_is_replaced(
    client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    headers = await sign_up(client)
    before = await put(client, headers, "D0001", quantity=1)

    refused = await put(client, headers, "D0153", quantity=1)
    assert refused.status_code == 409
    assert refused.json()["reason_code"] == "DIFFERENT_RESTAURANT"
    assert (await client.get("/api/cart", headers=headers)).json() == before.json()

    replaced = await put(client, headers, "D0153", quantity=1, replace_cart=True)
    assert replaced.status_code == 200
    assert [item["dish_id"] for item in replaced.json()["items"]] == ["D0153"]


async def test_unknown_dish_gives_404(client: AsyncClient) -> None:
    response = await put(client, await sign_up(client), "D9999", quantity=1)

    assert response.status_code == 404
    assert response.json() == {"detail": "There is no Dish D9999"}


@pytest.mark.parametrize(
    ("dish_id", "body"),
    [
        ("D0001", {}),
        ("D0001", {"quantity": -1}),
        ("D0001", {"quantity": 51}),
        ("D0001", {"quantity": True}),
        ("D0001", {"quantity": "1"}),
        ("D0001", {"quantity": 1, "replace_cart": "yes"}),
        ("D0001", {"quantity": 1, "replace_crat": True}),
        ("D0001", {"quantity": 1, "customer_id": str(uuid.uuid4())}),
        ("D0001%00", {"quantity": 1}),  # %00 is a NUL character
    ],
)
async def test_bad_value_gives_422(
    client: AsyncClient, seed_restaurants, dish_id: str, body: dict
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)

    assert (await put(client, headers, dish_id, **body)).status_code == 422
    assert (await client.get("/api/cart", headers=headers)).json() == EMPTY


async def test_quantity_false_does_not_remove_the_dish(
    client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    before = await put(client, headers, "D0001", quantity=2)

    assert (await put(client, headers, "D0001", quantity=False)).status_code == 422
    assert (await client.get("/api/cart", headers=headers)).json() == before.json()


async def test_no_token_gives_401(client: AsyncClient) -> None:
    assert (await client.get("/api/cart")).status_code == 401
    assert (await put(client, {}, "D0001", quantity=1)).status_code == 401


async def test_one_customer_never_sees_or_changes_anothers_cart(
    client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    asha = await sign_up(client)
    ravi = await sign_up(client, email="ravi@example.com")
    ashas_cart = (await put(client, asha, "D0001", quantity=2)).json()

    assert (await client.get("/api/cart", headers=ravi)).json() == EMPTY
    assert (await put(client, ravi, "D0001", quantity=0)).json() == EMPTY
    assert (await client.get("/api/cart", headers=asha)).json() == ashas_cart
