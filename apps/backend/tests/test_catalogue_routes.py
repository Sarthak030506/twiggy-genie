import pytest
from httpx import AsyncClient

from tests.test_auth_routes import sign_up

# sign_up() makes a veg Customer with a peanut Allergen, in Indiranagar, Bengaluru.


async def test_search_with_filters(client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001", "R007")
    headers = await sign_up(client)

    response = await client.get(
        "/api/restaurants?cuisine=desserts&max_price=148&veg_only=true", headers=headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_restaurants"] == 1
    assert body["hidden"] == {"ALLERGEN_BLOCKED": 2}  # two Peanut Chikkis at Rs 148
    [restaurant] = body["restaurants"]
    assert restaurant["name"] == "Dosa Junction 7"
    assert restaurant["dishes"][0] == {
        "id": "D0169",
        "name": "Gulab Jamun (Regular)",
        "veg_type": "veg",
        "jain_friendly": False,
        "spice_level": 1,
        "allergens": ["dairy", "gluten"],
        "price": 148,
        "rating": 4.8,
        "eta_minutes": 29,  # 10 to cook, 19 to ride
        "reason_code": None,
    }


async def test_menu(client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)

    response = await client.get("/api/restaurants/R001/menu", headers=headers)

    assert response.status_code == 200
    reason_codes = {dish["id"]: dish["reason_code"] for dish in response.json()["dishes"]}
    assert len(reason_codes) == 25
    assert reason_codes["D0001"] is None
    assert reason_codes["D0002"] == "DIET_BLOCKED"
    assert reason_codes["D0010"] == "ALLERGEN_BLOCKED"


async def test_no_response_holds_a_description(client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R007")
    headers = await sign_up(client)

    for url in ("/api/restaurants", "/api/restaurants/R007/menu"):
        text = (await client.get(url, headers=headers)).text
        assert "Dosa Junction 7" in text
        assert "every other restaurant" not in text
        assert "description" not in text


async def test_no_token_gives_401(client: AsyncClient) -> None:
    assert (await client.get("/api/restaurants")).status_code == 401
    assert (await client.get("/api/restaurants/R001/menu")).status_code == 401


async def test_unknown_restaurant_gives_404(client: AsyncClient) -> None:
    response = await client.get("/api/restaurants/R999/menu", headers=await sign_up(client))

    assert response.status_code == 404
    assert response.json() == {"detail": "There is no Restaurant R999"}


@pytest.mark.parametrize(
    "path",
    [
        "?max_prise=300",
        "?max_price=-1",
        "?min_spice=6",
        "?min_spice=4&max_spice=2",
        "?dish_name=do%00sa",  # %00 is a NUL character
        "/R001%00/menu",
    ],
)
async def test_bad_value_gives_422(client: AsyncClient, path: str) -> None:
    response = await client.get(f"/api/restaurants{path}", headers=await sign_up(client))

    assert response.status_code == 422
