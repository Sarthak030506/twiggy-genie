"""The two checks before Genie may call place_order. See docs/design/genie.md, section 2.

They are not Guardrails: those are in app/services/ and protect every caller. These two need a
Conversation, which only Genie has.
"""

import json
from typing import Any

MESSAGES = {
    "PREVIEW_NOT_SEEN": (
        "The Customer has not answered this Order Preview yet. Show it to them, ask for a yes and "
        "end your reply. If there is no Order Preview, call preview_order first."
    ),
    "HIGH_VALUE_NOT_ASKED": (
        "The Customer has not been asked about the high amount yet. Call place_order without "
        "acknowledge_high_value. When it is refused, ask them about the amount and end your reply."
    ),
}


def read_json(text: Any) -> dict[str, Any]:
    """The JSON object in a text. Anything else, such as broken JSON, gives an empty one."""
    try:
        value = json.loads(text)
    except (TypeError, ValueError):  # not a text, or not JSON
        return {}
    return value if isinstance(value, dict) else {}


def read_result(output: Any) -> dict[str, Any]:
    """The fields of a Tool result. /mcp gives a list with one text part, and our own refusal is
    plain text."""
    if isinstance(output, list):
        output = output[0].get("text") if output else None
    return read_json(output)


def refuse_place_order(
    earlier: list[dict[str, Any]], arguments: dict[str, Any]
) -> dict[str, str] | None:
    """`earlier` holds the items saved before this Turn. None lets the call through."""
    confirmation_id = arguments.get("confirmation_id")
    previewed = False
    refused_as_high_value = False

    call: dict[str, Any] = {}
    for item in earlier:
        if item.get("type") == "function_call":
            call = item  # its result is the next item, because the two are saved together
        elif item.get("type") == "function_call_output":
            result = read_result(item.get("output"))
            if call.get("name") == "preview_order":
                if result.get("confirmation_id") == confirmation_id:
                    previewed = True
            elif call.get("name") == "place_order":
                asked_for = read_json(call.get("arguments")).get("confirmation_id")
                if (
                    asked_for == confirmation_id
                    and result.get("reason_code") == "HIGH_VALUE_NOT_ACKNOWLEDGED"
                ):
                    refused_as_high_value = True

    # Without the first half, a missing Confirmation ID would match a refused Order Preview, which
    # has none either.
    if not confirmation_id or not previewed:
        return refusal("PREVIEW_NOT_SEEN")
    if arguments.get("acknowledge_high_value") and not refused_as_high_value:
        return refusal("HIGH_VALUE_NOT_ASKED")
    return None


def refusal(reason_code: str) -> dict[str, str]:
    """The same shape as a refusal from a service."""
    return {"reason_code": reason_code, "message": MESSAGES[reason_code]}
