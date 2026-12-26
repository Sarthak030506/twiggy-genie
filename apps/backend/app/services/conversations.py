"""Starting, listing, loading and adding to a Conversation. A Customer reaches only their own."""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Conversation, Message
from app.services.orders import parse_id

LIST_LIMIT = 50
FIRST_MESSAGE_LENGTH = 100  # a message can be of any length, and the list shows one line


class UnknownConversationError(Exception):
    """This Customer has no Conversation with this id. Another Customer's gives the same error."""


class ConversationSummary(BaseModel):
    conversation_id: uuid.UUID
    first_message: str  # the start of what the Customer wrote first
    last_message_at: datetime


async def start_conversation(session: AsyncSession, customer_id: uuid.UUID) -> str:
    """Saves an empty Conversation and returns its id."""
    conversation = Conversation(customer_id=customer_id, created_at=datetime.now(UTC))
    session.add(conversation)
    await session.commit()
    return str(conversation.id)


async def list_conversations(
    session: AsyncSession, customer_id: uuid.UUID
) -> list[ConversationSummary]:
    """This Customer's Conversations, the one with the latest message first."""
    # Message ids count up, so the lowest is the first message and the highest the last. The inner
    # join leaves out a Conversation without messages.
    ends = (
        select(func.min(Message.id).label("first_id"), func.max(Message.id).label("last_id"))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.customer_id == customer_id)
        .group_by(Message.conversation_id)
        .subquery()
    )
    first, last = aliased(Message), aliased(Message)
    rows = await session.execute(
        select(
            first.conversation_id,
            # A Turn saves the Customer's message before anything else, so `first` is always theirs.
            func.left(first.item["content"].astext, FIRST_MESSAGE_LENGTH).label("first_message"),
            last.created_at.label("last_message_at"),
        )
        .select_from(ends)
        .join(first, first.id == ends.c.first_id)
        .join(last, last.id == ends.c.last_id)
        .order_by(ends.c.last_id.desc())
        .limit(LIST_LIMIT)
    )
    return [ConversationSummary.model_validate(row, from_attributes=True) for row in rows]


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


async def load_messages(
    session: AsyncSession, customer_id: uuid.UUID, conversation_id: str
) -> list[Message]:
    """Every saved item with the time it was saved, oldest first."""
    found = await check_conversation(session, customer_id, conversation_id)
    messages = await session.scalars(
        select(Message).where(Message.conversation_id == found).order_by(Message.id)
    )
    return list(messages)


async def load_items(
    session: AsyncSession, customer_id: uuid.UUID, conversation_id: str
) -> list[dict[str, Any]]:
    """Every saved item, oldest first. This is what the model gets."""
    messages = await load_messages(session, customer_id, conversation_id)
    return [message.item for message in messages]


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
