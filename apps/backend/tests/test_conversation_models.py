import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Customer, Message

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)


async def add_conversation(session: AsyncSession) -> Conversation:
    customer = Customer()
    session.add(customer)
    await session.flush()  # the Customer row must exist before the Conversation points to it
    conversation = Conversation(customer_id=customer.id, created_at=NOW)
    session.add(conversation)
    await session.flush()
    return conversation


async def test_a_conversation_needs_a_customer_that_exists(session: AsyncSession) -> None:
    session.add(Conversation(customer_id=uuid.uuid4(), created_at=NOW))

    with pytest.raises(IntegrityError, match="fk_conversations_customer_id"):
        await session.flush()


async def test_a_conversation_without_a_customer_is_refused(session: AsyncSession) -> None:
    session.add(Conversation(created_at=NOW))

    with pytest.raises(IntegrityError, match="customer_id"):
        await session.flush()


async def test_a_message_needs_a_conversation_that_exists(session: AsyncSession) -> None:
    session.add(Message(conversation_id=uuid.uuid4(), item={}, created_at=NOW))

    with pytest.raises(IntegrityError, match="fk_messages_conversation_id"):
        await session.flush()


async def test_message_ids_count_up(session: AsyncSession) -> None:
    conversation = await add_conversation(session)
    ids = []
    for _ in range(3):
        message = Message(conversation_id=conversation.id, item={}, created_at=NOW)
        session.add(message)
        await session.flush()
        ids.append(message.id)

    assert ids == sorted(set(ids))


async def test_an_item_comes_back_exactly_as_it_was_saved(session: AsyncSession) -> None:
    item = {
        "type": "function_call_output",
        "call_id": "call_1",
        "output": [{"type": "input_text", "text": '{"total": 343, "name": "मसाला डोसा"}'}],
        "extra": {"flag": True, "blank": None, "number": 4.5},
    }
    conversation = await add_conversation(session)
    message = Message(conversation_id=conversation.id, item=item, created_at=NOW)
    session.add(message)
    await session.flush()
    await session.refresh(message)  # read the row back from Postgres

    assert message.item == item
