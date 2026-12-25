"""Starting, loading and adding to a Conversation. A Customer reaches only their own."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Message
from app.services.orders import parse_id


class UnknownConversationError(Exception):
    """This Customer has no Conversation with this id. Another Customer's gives the same error."""


async def start_conversation(session: AsyncSession, customer_id: uuid.UUID) -> str:
    """Saves an empty Conversation and returns its id."""
    conversation = Conversation(customer_id=customer_id, created_at=datetime.now(UTC))
    session.add(conversation)
    await session.commit()
    return str(conversation.id)


async def check_conversation(
    session: AsyncSession, customer_id: uuid.UUID, conversation_id: str
) -> uuid.UUID:
    """The id, if this Customer has such a Conversation."""
    # For a text that is not an id, parse_id gives None, and no Conversation has a blank id.
    found = await session.scalar(
        select(Conversation.id).where(
            Conversation.id == parse_id(conversation_id), Conversation.customer_id == customer_id
        )
    )
    if found is None:
        raise UnknownConversationError("There is no such Conversation")
    return found


async def load_items(
    session: AsyncSession, customer_id: uuid.UUID, conversation_id: str
) -> list[dict[str, Any]]:
    """Every saved item, oldest first."""
    found = await check_conversation(session, customer_id, conversation_id)
    items = await session.scalars(
        select(Message.item).where(Message.conversation_id == found).order_by(Message.id)
    )
    return list(items)


async def add_items(
    session: AsyncSession,
    customer_id: uuid.UUID,
    conversation_id: str,
    items: list[dict[str, Any]],
) -> None:
    """Saves the items in this order. One commit, so either all of them are kept or none."""
    found = await check_conversation(session, customer_id, conversation_id)
    now = datetime.now(UTC)
    session.add_all(Message(conversation_id=found, item=item, created_at=now) for item in items)
    await session.commit()
