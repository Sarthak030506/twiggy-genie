import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer, Message
from app.services.conversations import (
    UnknownConversationError,
    add_items,
    load_items,
    start_conversation,
)


async def add_customer(session: AsyncSession) -> uuid.UUID:
    customer = Customer()
    session.add(customer)
    await session.flush()
    return customer.id


def say(text: str) -> dict:
    return {"role": "user", "content": text}


async def test_a_new_conversation_is_empty(session: AsyncSession) -> None:
    asha = await add_customer(session)
    conversation_id = await start_conversation(session, asha)

    assert await load_items(session, asha, conversation_id) == []


async def test_items_come_back_in_the_order_they_were_added(session: AsyncSession) -> None:
    asha = await add_customer(session)
    conversation_id = await start_conversation(session, asha)
    other_id = await start_conversation(session, asha)

    await add_items(session, asha, conversation_id, [say("one")])
    await add_items(session, asha, other_id, [say("not in this one")])
    await add_items(session, asha, conversation_id, [say("two"), say("three"), say("four")])
    await add_items(session, asha, conversation_id, [say("five")])

    loaded = await load_items(session, asha, conversation_id)
    assert loaded == [say(text) for text in ("one", "two", "three", "four", "five")]


@pytest.mark.parametrize("kind", ["unknown", "not an id", "another Customer's"])
async def test_a_conversation_that_is_not_yours_is_unknown(
    session: AsyncSession, kind: str
) -> None:
    asha = await add_customer(session)
    ravi = await add_customer(session)
    ravis_id = await start_conversation(session, ravi)
    await add_items(session, ravi, ravis_id, [say("hello")])
    conversation_id = {
        "unknown": str(uuid.uuid4()),
        "not an id": "fake",
        "another Customer's": ravis_id,
    }[kind]

    # The same words each time, so the answer does not reveal that a Conversation exists.
    with pytest.raises(UnknownConversationError, match="^There is no such Conversation$"):
        await load_items(session, asha, conversation_id)
    with pytest.raises(UnknownConversationError, match="^There is no such Conversation$"):
        await add_items(session, asha, conversation_id, [say("mine now")])

    assert await load_items(session, ravi, ravis_id) == [say("hello")]


async def test_items_added_in_one_call_are_saved_together(session: AsyncSession) -> None:
    asha = await add_customer(session)
    conversation_id = await start_conversation(session, asha)

    # Postgres refuses a NUL character in JSONB, so the second item cannot be saved.
    with pytest.raises(DBAPIError):
        await add_items(session, asha, conversation_id, [say("fine"), say("broken \x00")])
    await session.rollback()

    assert await session.scalar(select(func.count()).select_from(Message)) == 0
