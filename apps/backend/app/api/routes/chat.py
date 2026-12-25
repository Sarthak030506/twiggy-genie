"""Chatting with Genie: one Turn as a stream of events, and old Conversations to read again."""

import uuid
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.genie import run_turn, to_event
from app.api.schemas.chat import ChatIn, ConversationOut
from app.core.auth import Caller, get_caller, get_customer_id
from app.core.database import get_session, open_session
from app.services import conversations
from app.services.conversations import (
    ConversationSummary,
    UnknownConversationError,
    check_conversation,
    load_items,
    start_conversation,
)

router = APIRouter(prefix="/api")

# The Conversations with a Turn running now. In memory, so it relies on there being one process.
running: set[str] = set()


async def open_turn(
    body: ChatIn, caller: Annotated[Caller, Depends(get_caller)]
) -> AsyncIterator[AsyncGenerator[dict[str, Any]]]:
    """A dependency, because FastAPI runs the part after `yield` once the stream has ended, also
    when the caller has gone. The 404 and 409 are sent before the stream starts."""
    async with open_session() as session:
        if body.conversation_id is None:
            conversation_id = await start_conversation(session, caller.customer_id)
        else:
            try:
                found = await check_conversation(session, caller.customer_id, body.conversation_id)
            except UnknownConversationError as error:
                raise HTTPException(status_code=404, detail=str(error)) from None
            conversation_id = str(found)  # one spelling, because an id can also be in capitals

    # No await between these two lines, so a second request cannot come in between.
    if conversation_id in running:
        raise HTTPException(status_code=409, detail="Genie is still answering your last message")
    running.add(conversation_id)
    events = run_turn(caller.customer_id, caller.token, conversation_id, body.message)
    try:
        yield events
    finally:
        try:
            await events.aclose()  # stops the Turn, if it is not over yet
        finally:
            running.discard(conversation_id)


# EventSourceResponse sends each ServerSentEvent at once, asks proxies not to hold it back, and
# sends an empty comment every 15 seconds, so that a slow Turn does not look like a dead connection.
@router.post("/chat", response_class=EventSourceResponse)
async def chat(
    events: Annotated[AsyncGenerator[dict[str, Any]], Depends(open_turn)],
) -> AsyncIterator[ServerSentEvent]:
    """Runs one Turn. Without a `conversation_id`, a new Conversation starts."""
    async for event in events:
        yield ServerSentEvent(event=event.pop("type"), data=event)


@router.get("/conversations")
async def list_conversations(
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[ConversationSummary]:
    """The caller's Conversations, the one with the latest message first."""
    return await conversations.list_conversations(session, customer_id)


@router.get("/conversations/{conversation_id}")
async def read_conversation(
    conversation_id: str,
    customer_id: Annotated[uuid.UUID, Depends(get_customer_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ConversationOut:
    try:
        items = await load_items(session, customer_id, conversation_id)
    except UnknownConversationError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    return ConversationOut(
        conversation_id=conversation_id, messages=[to_event(item) for item in items]
    )
