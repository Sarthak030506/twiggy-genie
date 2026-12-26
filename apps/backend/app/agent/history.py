"""A saved Conversation as the Customer sees it, with the Order Updates of its Orders in between.

Genie does not read this: it gets only the saved items, from load_items.
"""

import heapq
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.genie import to_event
from app.services.conversations import load_messages
from app.services.orders import find_order_updates


async def read_history(
    session: AsyncSession, customer_id: uuid.UUID, conversation_id: str
) -> list[dict[str, Any]]:
    saved = [
        (message.created_at, to_event(message.item))
        for message in await load_messages(session, customer_id, conversation_id)
    ]
    placed = find_placed(saved)
    updates = []
    for update in await find_order_updates(session, customer_id, list(placed)):
        # Never above the result that returned the Order, however long the call took.
        place = max(update.at, placed[str(update.order_id)])
        fields = update.model_dump() | {"order_id": str(update.order_id)}
        updates.append((place, {"type": "order_update"} | fields))

    updates.sort(key=lambda entry: entry[0])  # by place, which can differ from the time

    # Joins two sorted lists by time. At the same time the saved item comes first, so nothing gets
    # between a Tool call and its result, which are saved together.
    merged = heapq.merge(saved, updates, key=lambda entry: entry[0])
    events = [event for _, event in merged]

    # A Tool call is saved once it has finished, so a cancel by Genie is older than its own call. It
    # goes below the call and its result, which is always the item after the call.
    for i in range(len(events) - 2):
        cancelled = events[i].get("status") == "CANCELLED"
        if cancelled and events[i + 1].get("name") == "cancel_order":
            events[i : i + 3] = [events[i + 1], events[i + 2], events[i]]
    return events


def find_placed(saved: list[tuple[datetime, dict[str, Any]]]) -> dict[str, datetime]:
    """The id of each Order that place_order returned here, with the time of the first such result.

    The refusal CONFIRMATION_USED counts too: it names the Order whose first answer was lost.
    """
    calls = set()
    placed: dict[str, datetime] = {}
    for time, event in saved:
        if event["type"] == "tool_call" and event["name"] == "place_order":
            calls.add(event["call_id"])
        if event["type"] == "tool_result" and event["call_id"] in calls:
            result = event["result"]
            if isinstance(result, dict) and result.get("order_id"):
                placed.setdefault(result["order_id"], time)
    return placed
