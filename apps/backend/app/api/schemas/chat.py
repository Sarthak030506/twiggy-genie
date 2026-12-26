"""Request and response shapes for chatting with Genie. The events are in app/agent/genie.py."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.api.schemas.auth import Text


class ChatIn(BaseModel, extra="forbid"):
    message: Text = Field(min_length=1)
    # Any text, so one that is not an id gets a 404 and not a 422. None starts a new Conversation.
    conversation_id: str | None = None


class CustomerMessageOut(BaseModel):
    type: Literal["customer_message"]
    text: str


class TextOut(BaseModel):
    """A whole reply of Genie, which the stream sends in pieces."""

    type: Literal["text"]
    text: str


class ToolCallOut(BaseModel):
    type: Literal["tool_call"]
    call_id: str
    name: str
    arguments: dict[str, Any]


class ToolResultOut(BaseModel):
    type: Literal["tool_result"]
    call_id: str
    result: dict[str, Any] | str | None  # a mistake in the call gives only a text
    refused: bool


class OrderUpdateOut(BaseModel):
    """Not saved and not from Genie: the server works it out when the Conversation is read."""

    type: Literal["order_update"]
    order_id: str
    restaurant_name: str
    status: str
    at: datetime


class ConversationOut(BaseModel):
    conversation_id: str
    # `type` says which of the five shapes an item has.
    messages: list[
        Annotated[
            CustomerMessageOut | TextOut | ToolCallOut | ToolResultOut | OrderUpdateOut,
            Field(discriminator="type"),
        ]
    ]
