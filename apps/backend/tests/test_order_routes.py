import asyncio
import uuid
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order
from tests.test_auth_routes import sign_up
from tests.test_cart_routes import EMPTY, put
from tests.test_chat_routes import events_in, stream
from tests.test_orders_service import set_price

# sign_up() makes a veg Customer with a peanut Allergen, in Indiranagar, Bengaluru.


async def preview(client: AsyncClient, headers: dict):
    return await client.post("/api/order-previews", headers=headers)


async def place(client: AsyncClient, headers: dict, **body):
    return await client.post("/api/orders", headers=headers, json=body)


async def add_order(client: AsyncClient, headers: dict) -> tuple[str, str]:
    """Orders one Dosa. Returns the Order's id and its Confirmation ID. Needs R001."""
    await put(client, headers, "D0001", quantity=1)
    confirmation_id = (await preview(client, headers)).json()["confirmation_id"]
    order = await place(client, headers, confirmation_id=confirmation_id)
    return order.json()["order_id"], confirmation_id


async def deliver(session: AsyncSession, order_id: str) -> None:
    order = await session.get_one(Order, uuid.UUID(order_id))
    order.placed_at -= timedelta(days=1)
    await session.commit()


async def test_from_cart_to_cancel(client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    await put(client, headers, "D0001", quantity=2)

    previewed = await preview(client, headers)
    assert previewed.status_code == 201
    summary = {
        "restaurant_name": "Chaat Hub 1",
        "items": [
            {
                "dish_id": "D0001",
                "name": "Mysore Masala Dosa",
                "unit_price": 343,
                "quantity": 2,
            }
        ],
        "address": "Flat 4, 12th Main, Indiranagar, Bengaluru",
        "total": 686,
        "eta_minutes": 29,
    }
    body = previewed.json()
    confirmation_id = body.pop("confirmation_id")
    assert body.pop("expires_at")
    warnings = body.pop("warnings")
    assert body == {**summary, "needs_high_value_acknowledgement": False}
    assert [warning["code"] for warning in warnings] == ["OVER_BUDGET"]  # sign_up() has Rs 500

    placed = await place(client, headers, confirmation_id=confirmation_id)
    assert placed.status_code == 201
    order = placed.json()
    order_id, placed_at = order["order_id"], order["placed_at"]
    assert order == {
        **summary,
        "order_id": order_id,
        "status": "PLACED",
        "placed_at": placed_at,
        "cancelled_at": None,
    }
    assert (await client.get("/api/cart", headers=headers)).json() == EMPTY
    assert (await client.get(f"/api/orders/{order_id}", headers=headers)).json() == order

    cancelled = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    read = await client.get(f"/api/orders/{order_id}", headers=headers)
    assert read.json() == cancelled.json()


async def test_the_list_holds_your_own_orders_on_the_way(
    client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    asha = await sign_up(client)
    ravi = await sign_up(client, email="ravi@example.com")

    async def listed(headers: dict) -> list[tuple[str, str]]:
        response = await client.get("/api/orders", headers=headers)
        assert response.status_code == 200
        return [(order["order_id"], order["status"]) for order in response.json()]

    assert await listed(asha) == []
    first, _ = await add_order(client, asha)
    second, _ = await add_order(client, asha)
    assert await listed(asha) == [(second, "PLACED"), (first, "PLACED")]
    assert await listed(ravi) == []

    await deliver(session, first)
    assert await listed(asha) == [(second, "PLACED")]
    await deliver(session, second)
    assert await listed(asha) == [(second, "DELIVERED")]  # none is on the way


async def test_an_empty_cart_gives_409(client: AsyncClient) -> None:
    response = await preview(client, await sign_up(client))

    assert response.status_code == 409
    assert response.json() == {
        "reason_code": "EMPTY_CART",
        "message": "The Cart is empty. Add a Dish first.",
    }


async def test_a_made_up_confirmation_id_gives_409(client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    await put(client, headers, "D0001", quantity=1)

    response = await place(client, headers, confirmation_id="fake")

    assert response.status_code == 409
    assert response.json()["reason_code"] == "CONFIRMATION_INVALID"
    assert "order_id" not in response.json()


async def test_a_second_use_gives_409_with_the_order_id(
    client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    order_id, confirmation_id = await add_order(client, headers)

    response = await place(client, headers, confirmation_id=confirmation_id)

    assert response.status_code == 409
    assert response.json()["reason_code"] == "CONFIRMATION_USED"
    assert response.json()["order_id"] == order_id


async def test_above_2000_gives_409_without_the_flag(
    client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    await set_price(session, "D0001", 2001)
    headers = await sign_up(client)
    await put(client, headers, "D0001", quantity=1)
    body = (await preview(client, headers)).json()
    assert body["needs_high_value_acknowledgement"] is True
    confirmation_id = body["confirmation_id"]

    refused = await place(client, headers, confirmation_id=confirmation_id)
    assert refused.status_code == 409
    assert refused.json()["reason_code"] == "HIGH_VALUE_NOT_ACKNOWLEDGED"

    placed = await place(
        client, headers, confirmation_id=confirmation_id, acknowledge_high_value=True
    )
    assert (placed.status_code, placed.json()["total"]) == (201, 2001)


async def test_cancelling_too_late_gives_409(
    client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    order_id, _ = await add_order(client, headers)
    await deliver(session, order_id)

    response = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)

    assert response.status_code == 409
    assert response.json()["reason_code"] == "TOO_LATE_TO_CANCEL"


async def test_a_delivered_order_gives_one_event_and_the_stream_ends(
    client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    order_id, _ = await add_order(client, headers)
    await deliver(session, order_id)

    response = await client.get(f"/api/orders/{order_id}/events", headers=headers)

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/event-stream")
    order = (await client.get(f"/api/orders/{order_id}", headers=headers)).json()
    assert order["status"] == "DELIVERED"
    assert events_in(response.text) == [{"type": "order"} | order]


async def test_the_first_event_comes_at_once_and_leaving_ends_the_stream(
    client: AsyncClient, seed_restaurants, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.orders.CHECK_SECONDS", 0.01)
    await seed_restaurants("R001")
    headers = await sign_up(client)
    order_id, _ = await add_order(client, headers)
    gone = asyncio.Event()
    pieces = []

    def on_piece(piece: str) -> None:
        pieces.append(piece)
        if "event: order\n" in piece:
            gone.set()

    # The Order stays PLACED, so this only returns if the event came while the stream was open, and
    # if the loop stopped once the caller had gone. Otherwise it fails after 20 seconds.
    await stream(headers, on_piece, gone, "GET", f"/api/orders/{order_id}/events")

    assert [event["status"] for event in events_in("".join(pieces))] == ["PLACED"]


@pytest.mark.parametrize("order_id", ["fake", "%00", str(uuid.uuid4())])  # %00 is a NUL character
async def test_an_unknown_order_gives_404(client: AsyncClient, order_id: str) -> None:
    headers = await sign_up(client)

    assert (await client.get(f"/api/orders/{order_id}", headers=headers)).status_code == 404
    followed = await client.get(f"/api/orders/{order_id}/events", headers=headers)
    assert followed.status_code == 404
    cancelled = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"confirmation_id": None},
        {"acknowledge_high_valu": True},
        {"acknowledge_high_value": "yes"},
        {"acknowledge_high_value": 1},
        {"address": "Flat 9, Lake Road"},
        {"customer_id": str(uuid.uuid4())},
    ],
)
async def test_a_bad_body_gives_422_and_places_nothing(
    client: AsyncClient, seed_restaurants, changes: dict
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    await put(client, headers, "D0001", quantity=1)
    confirmation_id = (await preview(client, headers)).json()["confirmation_id"]

    response = await place(client, headers, **{"confirmation_id": confirmation_id, **changes})

    assert response.status_code == 422
    # The Confirmation ID was not used up.
    assert (await place(client, headers, confirmation_id=confirmation_id)).status_code == 201


async def test_a_missing_confirmation_id_gives_422(client: AsyncClient) -> None:
    assert (await place(client, await sign_up(client))).status_code == 422


async def test_no_token_gives_401(client: AsyncClient) -> None:
    order_id = uuid.uuid4()

    assert (await preview(client, {})).status_code == 401
    assert (await place(client, {}, confirmation_id="fake")).status_code == 401
    assert (await client.get("/api/orders")).status_code == 401
    assert (await client.get(f"/api/orders/{order_id}")).status_code == 401
    assert (await client.get(f"/api/orders/{order_id}/events")).status_code == 401
    assert (await client.post(f"/api/orders/{order_id}/cancel")).status_code == 401


async def test_one_customer_never_reads_places_or_cancels_anothers_order(
    client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    asha = await sign_up(client)
    ravi = await sign_up(client, email="ravi@example.com")
    ashas_order, _ = await add_order(client, asha)
    # Both have the same Cart now, so only the Customer differs.
    await put(client, asha, "D0001", quantity=1)
    await put(client, ravi, "D0001", quantity=1)
    ashas_id = (await preview(client, asha)).json()["confirmation_id"]

    placed = await place(client, ravi, confirmation_id=ashas_id)
    assert placed.status_code == 409
    assert placed.json()["reason_code"] == "CONFIRMATION_INVALID"
    assert (await client.get(f"/api/orders/{ashas_order}", headers=ravi)).status_code == 404
    followed = await client.get(f"/api/orders/{ashas_order}/events", headers=ravi)
    assert followed.status_code == 404
    cancelled = await client.post(f"/api/orders/{ashas_order}/cancel", headers=ravi)
    assert cancelled.status_code == 404

    order = await client.get(f"/api/orders/{ashas_order}", headers=asha)
    assert order.json()["status"] == "PLACED"
    assert (await place(client, asha, confirmation_id=ashas_id)).status_code == 201
