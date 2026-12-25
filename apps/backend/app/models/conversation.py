"""A Conversation with Genie and its messages. See docs/design/genie.md, section 1."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    created_at: Mapped[datetime]


class Message(Base):
    """One item of a Conversation: a Customer message, a reply, a Tool call or a Tool result."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)  # counts up, so it also gives the order
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    item: Mapped[dict[str, Any]] = mapped_column(JSONB)  # in the form the Agents SDK takes as input
    created_at: Mapped[datetime]
