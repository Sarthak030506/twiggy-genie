"""Where the Order Updates stand in a Conversation that is read."""

import json
import uuid
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.history import read_history
from app.models import Message, Order
from app.services.conversations import load_items, start_conversation
from app.services.orders import cancel_order
from tests.test_catalogue_service import add_customer
from tests.test_orders_service import add_order, order_again

ALL_FOUR = ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def say(text: str) -> list[dict]:
    return [{"role": "user", "content": text}]


def place(order_id: str, call_id: str = "1", **result) -> list[dict]:
    """A place_order call and its result, in the form the SDK saves them."""
    output = json.dumps({"order_id": order_id} | result)
    call = {"type": "function_call", "call_id": call_id, "name": "place_order", "arguments": "{}"}
    return [call, {"type": "function_call_output", "call_id": call_id, "output": output}]


async def save(
    session: AsyncSession, customer_id: uuid.UUID, *parts: tuple[datetime, list[dict]]
) -> str:
    """A Conversation with these items, each part saved at its own time."""
    conversation_id = await start_conversation(session, customer_id)
    for time, items in parts:
        for item in items:
            session.add(
                Message(conversation_id=uuid.UUID(conversation_id), item=item, created_at=time)
            )
            await session.flush()  # one by one, so that the ids count up in this order
    await session.commit()
    return conversation_id


async def read(session: AsyncSession, customer_id: uuid.UUID, conversation_id: str) -> list[str]:
    """One word for each event: its text, its Order Status or its type."""
    events = await read_history(session, customer_id, conversation_id)
    return [event.get("text") or event.get("status") or event["type"] for event in events]


async def delivered_order(session: AsyncSession) -> tuple[uuid.UUID, str, datetime, timedelta]:
    """A delivered Order: its Customer, its id, when it was placed, and how long it took."""
    customer_id, order_id = await add_order(session, 100)
    order = await session.get_one(Order, uuid.UUID(order_id))
    took = datetime.now(order.placed_at.tzinfo) - order.placed_at
    return customer_id, order_id, order.placed_at, took


async def test_a_message_stands_between_the_updates_it_was_sent_between(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id, placed_at, took = await delivered_order(session)
    conversation_id = await save(
        session,
        customer_id,
        (placed_at, say("yes")),
        (placed_at, place(order_id)),
        (placed_at + took * 0.4, say("where is it?")),
    )

    assert await read(session, customer_id, conversation_id) == [
        "yes",
        "tool_call",
        "tool_result",
        "ACCEPTED",
        "PREPARING",
        "where is it?",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]
    events = await read_history(session, customer_id, conversation_id)
    assert events[3] == {
        "type": "order_update",
        "order_id": order_id,
        "restaurant_name": "Chaat Hub 1",
        "status": "ACCEPTED",
        "at": events[3]["at"],
    }
    # Genie gets only what was saved.
    saved = await load_items(session, customer_id, conversation_id)
    assert saved == [*say("yes"), *place(order_id), *say("where is it?")]


async def test_no_update_stands_above_the_result_of_a_slow_place_order(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id, placed_at, took = await delivered_order(session)
    late = placed_at + took * 0.5  # two Order Statuses have started before the result was saved
    conversation_id = await save(
        session, customer_id, (placed_at, say("yes")), (late, place(order_id))
    )

    assert await read(session, customer_id, conversation_id) == [
        "yes",
        "tool_call",
        "tool_result",
        *ALL_FOUR,
    ]


async def test_an_order_returned_twice_has_its_updates_once(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id, placed_at, _ = await delivered_order(session)
    conversation_id = await save(
        session,
        customer_id,
        (placed_at, place(order_id, "1")),
        (placed_at, place(order_id, "2", reason_code="CONFIRMATION_USED")),
    )

    seen = await read(session, customer_id, conversation_id)
    assert [word for word in seen if word in ALL_FOUR] == ALL_FOUR


async def test_a_late_result_does_not_move_the_updates_of_another_order(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, first, placed_at, took = await delivered_order(session)
    second = await order_again(session, customer_id, 90)
    second_placed_at = (await session.get_one(Order, uuid.UUID(second))).placed_at
    conversation_id = await save(
        session,
        customer_id,
        (second_placed_at, place(second, "1")),
        (placed_at + took * 0.95, say("did the first one work?")),
        # Its first answer was lost, so this is the first result that names it.
        (placed_at + took * 0.95, place(first, "2", reason_code="CONFIRMATION_USED")),
    )

    seen = await read(session, customer_id, conversation_id)
    before = seen[: seen.index("did the first one work?")]
    assert before[2:] == ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"]  # all of the second Order


async def test_a_cancelled_order_ends_with_the_cancel(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id = await add_order(session, 15)
    await cancel_order(session, customer_id, order_id)
    placed_at = (await session.get_one(Order, uuid.UUID(order_id))).placed_at
    conversation_id = await save(session, customer_id, (placed_at, place(order_id)))

    assert (await read(session, customer_id, conversation_id))[2:] == ["ACCEPTED", "CANCELLED"]


async def test_a_cancel_by_genie_stands_below_its_tool_call(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id = await add_order(session, 15)
    await cancel_order(session, customer_id, order_id)
    order = await session.get_one(Order, uuid.UUID(order_id))
    cancel = place(order_id, "2")
    cancel[0]["name"] = "cancel_order"
    moment = timedelta(milliseconds=1)

    by_genie = await save(
        session,
        customer_id,
        (order.placed_at, place(order_id)),
        (order.cancelled_at - moment, say("cancel it")),
        (order.cancelled_at + moment, cancel),
    )
    expected = ["cancel it", "tool_call", "tool_result", "CANCELLED"]
    assert (await read(session, customer_id, by_genie))[3:] == expected

    # Cancelled with the button first. The later call changed nothing, so the line stays above.
    by_button = await save(
        session,
        customer_id,
        (order.placed_at, place(order_id)),
        (order.cancelled_at + moment, say("cancel it")),
        (order.cancelled_at + 2 * moment, cancel),
    )
    expected = ["CANCELLED", "cancel it", "tool_call", "tool_result"]
    assert (await read(session, customer_id, by_button))[3:] == expected


async def test_other_conversations_and_other_tools_have_no_updates(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id, placed_at, _ = await delivered_order(session)
    tracked = place(order_id)
    tracked[0]["name"] = "track_order"
    refused = place("", "2", reason_code="CART_CHANGED")
    conversation_id = await save(
        session, customer_id, (placed_at, say("where is it?") + tracked + refused)
    )

    assert await read(session, customer_id, conversation_id) == [
        "where is it?",
        *["tool_call", "tool_result"] * 2,
    ]


async def test_the_id_of_another_customers_order_gives_no_updates(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    _, ashas_order, placed_at, _ = await delivered_order(session)
    ravi = await add_customer(session)
    conversation_id = await save(session, ravi, (placed_at, place(ashas_order)))

    assert await read(session, ravi, conversation_id) == ["tool_call", "tool_result"]
