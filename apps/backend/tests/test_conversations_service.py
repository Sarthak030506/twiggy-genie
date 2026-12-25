import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer, Message
from app.services.conversations import (
    LIST_LIMIT,
    UnknownConversationError,
    add_items,
    list_conversations,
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


async def start_with(session: AsyncSession, customer_id: uuid.UUID, *texts: str) -> str:
    conversation_id = await start_conversation(session, customer_id)
    await add_items(session, customer_id, conversation_id, [say(text) for text in texts])
    return conversation_id


async def listed_messages(session: AsyncSession, customer_id: uuid.UUID) -> list[str]:
    return [found.first_message for found in await list_conversations(session, customer_id)]


async def test_the_list_holds_only_your_own_conversations(session: AsyncSession) -> None:
    asha = await add_customer(session)
    ravi = await add_customer(session)
    ashas_id = await start_with(session, asha, "a dosa")
    await start_with(session, ravi, "a biryani")

    [found] = await list_conversations(session, asha)

    assert str(found.conversation_id) == ashas_id
    assert found.first_message == "a dosa"
    saved_at = select(Message.created_at).where(Message.conversation_id == found.conversation_id)
    assert found.last_message_at == await session.scalar(saved_at)
    assert await list_conversations(session, await add_customer(session)) == []


async def test_a_new_message_moves_an_old_conversation_to_the_top(session: AsyncSession) -> None:
    asha = await add_customer(session)
    old_id = await start_with(session, asha, "old")
    await start_with(session, asha, "new")
    assert await listed_messages(session, asha) == ["new", "old"]
    before = (await list_conversations(session, asha))[1].last_message_at

    await add_items(session, asha, old_id, [say("one more thing")])

    # It moves, and still shows its first message.
    assert await listed_messages(session, asha) == ["old", "new"]
    assert (await list_conversations(session, asha))[0].last_message_at >= before


async def test_the_list_shows_the_customers_words_and_not_genies(session: AsyncSession) -> None:
    asha = await add_customer(session)
    reply = {"role": "assistant", "content": [{"type": "output_text", "text": "Here it is"}]}
    call = {"type": "function_call", "call_id": "1", "name": "view_cart", "arguments": "{}"}
    result = {"type": "function_call_output", "call_id": "1", "output": "{}"}
    conversation_id = await start_with(session, asha, "what is in my Cart?")
    await add_items(session, asha, conversation_id, [call, result, reply])

    assert await listed_messages(session, asha) == ["what is in my Cart?"]


async def test_a_conversation_without_messages_is_not_listed(session: AsyncSession) -> None:
    asha = await add_customer(session)
    await start_conversation(session, asha)

    assert await list_conversations(session, asha) == []


async def test_the_list_stops_at_its_limit_and_drops_the_oldest(session: AsyncSession) -> None:
    asha = await add_customer(session)
    for number in range(LIST_LIMIT + 1):
        await start_with(session, asha, str(number))

    messages = await listed_messages(session, asha)

    assert messages == [str(number) for number in range(LIST_LIMIT, 0, -1)]


async def test_a_long_first_message_is_cut(session: AsyncSession) -> None:
    asha = await add_customer(session)
    await start_with(session, asha, "डोसा " * 100)

    assert await listed_messages(session, asha) == ["डोसा " * 20]  # 100 characters, not bytes
