"""The two checks before place_order, from saved items alone: no database, model or SDK."""

import json
from itertools import count

import pytest

from app.agent.confirmation import refuse_place_order

ID = "7f0c9d1e-0000-4000-8000-000000000001"
OTHER_ID = "7f0c9d1e-0000-4000-8000-000000000002"

call_numbers = count(1)


def say(text: str) -> dict:
    return {"role": "user", "content": text}


def tool_call(name: str, result: dict | str, *, plain: bool = False, **arguments) -> list[dict]:
    """A Tool call and its result, as they are saved. `plain` gives the result as plain text."""
    call_id = f"call_{next(call_numbers)}"
    text = result if isinstance(result, str) else json.dumps(result)
    return [
        {
            "type": "function_call",
            "call_id": call_id,
            "name": name,
            "arguments": json.dumps(arguments),
        },
        {
            "type": "function_call_output",
            "call_id": call_id,
            "output": text if plain else [{"type": "input_text", "text": text}],
        },
    ]


def preview(confirmation_id: str = ID, **shape) -> list[dict]:
    return tool_call("preview_order", {"confirmation_id": confirmation_id, "total": 2400}, **shape)


def high_value_refusal(confirmation_id: str = ID, **shape) -> list[dict]:
    result = {"reason_code": "HIGH_VALUE_NOT_ACKNOWLEDGED", "message": "Above Rs 2,000."}
    return tool_call("place_order", result, confirmation_id=confirmation_id, **shape)


def code(earlier: list[dict], **arguments) -> str | None:
    refused = refuse_place_order(earlier, arguments)
    if refused is None:
        return None
    assert set(refused) == {"reason_code", "message"}
    return refused["reason_code"]


@pytest.mark.parametrize("earlier", [[], [say("dosa please")], preview(OTHER_ID)])
def test_without_an_earlier_preview_of_this_id_it_is_refused(earlier: list[dict]) -> None:
    assert code(earlier, confirmation_id=ID) == "PREVIEW_NOT_SEEN"


def test_an_earlier_preview_lets_the_call_through() -> None:
    assert code(preview(), confirmation_id=ID) is None
    # Also when other things happened around it.
    earlier = [*preview(OTHER_ID), *preview(), *tool_call("view_cart", {"items": []}), say("yes")]
    assert code(earlier, confirmation_id=ID) is None


@pytest.mark.parametrize(
    "earlier",
    [
        [say(ID)],
        [say(json.dumps({"confirmation_id": ID}))],
        tool_call("track_order", {"confirmation_id": ID}),
        tool_call("place_order", {"confirmation_id": ID}, confirmation_id=ID),
        # Inside a name in the preview's result, and not in its own field.
        tool_call("preview_order", {"restaurant_name": json.dumps({"confirmation_id": ID})}),
        # A result whose call was preview_order, followed by one from another Tool.
        [*preview(OTHER_ID), *tool_call("search_restaurants", {"confirmation_id": ID})],
    ],
)
def test_an_id_that_did_not_come_from_preview_order_does_not_count(earlier: list[dict]) -> None:
    assert code(earlier, confirmation_id=ID) == "PREVIEW_NOT_SEEN"


@pytest.mark.parametrize(
    "refusals", [[], high_value_refusal(OTHER_ID), tool_call("place_order", {}, confirmation_id=ID)]
)
def test_the_flag_needs_an_earlier_refusal_of_this_id(refusals: list[dict]) -> None:
    earlier = [*preview(), *refusals]

    refused = code(earlier, confirmation_id=ID, acknowledge_high_value=True)
    assert refused == "HIGH_VALUE_NOT_ASKED"
    assert code(earlier, confirmation_id=ID, acknowledge_high_value=False) is None


def test_the_flag_passes_after_the_refusal() -> None:
    earlier = [*preview(), *high_value_refusal(), say("yes, I know")]

    assert code(earlier, confirmation_id=ID, acknowledge_high_value=True) is None


def test_the_flag_alone_is_not_enough() -> None:
    refused = code(high_value_refusal(), confirmation_id=ID, acknowledge_high_value=True)

    assert refused == "PREVIEW_NOT_SEEN"


@pytest.mark.parametrize(
    "arguments",
    [{}, *({"confirmation_id": value} for value in (None, "", 7, True, [ID], {"id": ID}))],
)
def test_an_id_that_is_missing_empty_or_not_a_text_is_refused(arguments: dict) -> None:
    # The second preview was refused, so it has no Confirmation ID, like some of these calls.
    earlier = [*preview(), *tool_call("preview_order", {"reason_code": "EMPTY_CART"})]

    assert code(earlier, **arguments) == "PREVIEW_NOT_SEEN"


def test_both_shapes_of_a_result_are_read() -> None:
    earlier = [*preview(plain=True), *high_value_refusal(plain=True)]

    assert code(earlier, confirmation_id=ID, acknowledge_high_value=True) is None


@pytest.mark.parametrize("output", ["An error occurred", "[1, 2]", "null", "", [], None])
def test_a_result_that_is_not_a_json_object_is_skipped(output) -> None:
    broken = tool_call("preview_order", "")
    broken[1]["output"] = output

    assert code([*broken, *preview()], confirmation_id=ID) is None
    assert code(broken, confirmation_id=ID) == "PREVIEW_NOT_SEEN"


def test_an_earlier_call_with_broken_arguments_is_skipped() -> None:
    broken = high_value_refusal()
    broken[0]["arguments"] = "{bad"

    refused = code([*preview(), *broken], confirmation_id=ID, acknowledge_high_value=True)
    assert refused == "HIGH_VALUE_NOT_ASKED"
