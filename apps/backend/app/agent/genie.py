"""One Turn of Genie: the model, the Tools at /mcp, and the events the caller sees.

See docs/design/genie.md, sections 4 and 5.
"""

import json
import logging
import time
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from agents import (
    Agent,
    AsyncOpenAI,
    MaxTurnsExceeded,
    ModelSettings,
    OpenAIChatCompletionsModel,
    RunConfig,
    RunItem,
    Runner,
    ToolExecutionConfig,
    ToolGuardrailFunctionOutput,
    ToolInputGuardrailData,
    set_tracing_disabled,
    tool_input_guardrail,
)
from agents.mcp import MCPServerStreamableHttp

from app.agent.confirmation import read_json, refuse_place_order, result_text
from app.agent.prompt import build_prompt
from app.core.database import open_session
from app.core.settings import get_settings
from app.services.conversations import add_items, load_items
from app.services.preference_memory import find_usual
from app.services.profile import get_profile

logger = logging.getLogger(__name__)

set_tracing_disabled(True)  # or the SDK would send every Conversation to OpenAI

MAX_MODEL_CALLS = 12
MODEL_TIMEOUT = 60  # seconds without a word from the model
MCP_TIMEOUT = 30  # the SDK's own 5 seconds are too few for a database that has gone to sleep

NOT_SET_UP = "Genie is not set up on this server: LLM_API_KEY is empty."
TOO_MANY_STEPS = "This took too many steps, so I stopped. Please try a simpler request."
FAILED = "Something went wrong, so I had to stop. Please try again."


@tool_input_guardrail
def check_confirmation(data: ToolInputGuardrailData) -> ToolGuardrailFunctionOutput:
    """The SDK runs this before every Tool call. A refused call never reaches /mcp."""
    if data.context.tool_name == "place_order":
        earlier = data.context.context  # what run_turn passed as `context`
        refused = refuse_place_order(earlier, read_json(data.context.tool_arguments))
        if refused:
            return ToolGuardrailFunctionOutput.reject_content(json.dumps(refused))
    return ToolGuardrailFunctionOutput.allow()


def to_event(item: dict[str, Any]) -> dict[str, Any]:
    """A saved item in the shape the caller sees, both in the stream and when read again."""
    if item.get("type") == "function_call":
        arguments = read_json(item["arguments"])
        return {
            "type": "tool_call",
            "call_id": item["call_id"],
            "name": item["name"],
            "arguments": arguments,
        }
    if item.get("type") == "function_call_output":
        text = result_text(item["output"])
        fields = read_json(text)
        return {
            "type": "tool_result",
            "call_id": item["call_id"],
            "result": fields or text,  # a mistake in the call gives only a text
            "refused": "reason_code" in fields,
        }
    if item.get("role") == "user":
        return {"type": "customer_message", "text": item["content"]}
    # A reply. A model that declines to answer sends a part with "refusal" instead of "text".
    parts = [part.get("text") or part.get("refusal") or "" for part in item["content"]]
    return {"type": "text", "text": "".join(parts)}


def to_item(run_item: RunItem) -> dict[str, Any]:
    """What we save for something the SDK made."""
    item = dict(run_item.to_input_item())
    # The model can write broken JSON, and a provider may refuse to read it again next Turn.
    if item.get("type") == "function_call" and not read_json(item["arguments"]):
        item["arguments"] = "{}"
    return item


def total_cost(usages: list[dict[str, Any] | None]) -> float | None:
    """What the model calls of a Turn cost, in OpenRouter's credits. None if it did not say."""
    costs = [usage["cost"] for usage in usages if usage and usage.get("cost") is not None]
    return sum(costs) if costs else None


async def run_turn(
    customer_id: uuid.UUID, token: str, conversation_id: str, message: str
) -> AsyncGenerator[dict[str, Any]]:
    """Runs one Turn and yields its events. It never raises: a failure is the event `error`.

    Every session here is short. A Turn can take a minute, and holding a database connection for so
    long would leave none for REST and /mcp.
    """
    started = time.monotonic()
    yield {"type": "conversation", "conversation_id": conversation_id}

    async def save(items: list[dict[str, Any]]) -> None:
        async with open_session() as session:
            await add_items(session, customer_id, conversation_id, items)

    try:
        async with open_session() as session:
            earlier = await load_items(session, customer_id, conversation_id)
            profile, address = await get_profile(session, customer_id)
            usual = await find_usual(session, customer_id)
        question = {"role": "user", "content": message}
        await save([question])

        settings = get_settings()
        if not settings.llm_api_key:
            # The OpenAI library would look for OPENAI_API_KEY and send that one to OpenRouter.
            logger.error(NOT_SET_UP)
            yield {"type": "error", "message": NOT_SET_UP}
            return

        async with (
            AsyncOpenAI(
                base_url=settings.llm_base_url, api_key=settings.llm_api_key, timeout=MODEL_TIMEOUT
            ) as client,
            MCPServerStreamableHttp(
                {
                    "url": settings.mcp_url,
                    "headers": {"Authorization": f"Bearer {token}"},
                    "timeout": MCP_TIMEOUT,
                },
                client_session_timeout_seconds=MCP_TIMEOUT,
                cache_tools_list=True,  # or it would be fetched again before every model call
                tool_input_guardrails=[check_confirmation],
            ) as tools,
        ):
            models = [settings.llm_model, settings.llm_fallback_model]
            agent = Agent(
                name="Genie",
                instructions=build_prompt(profile, address, usual),
                model=OpenAIChatCompletionsModel(settings.llm_model, client),
                model_settings=ModelSettings(
                    parallel_tool_calls=False,  # asks the model for one Tool call at a time
                    include_usage=True,
                    preserve_raw_usage=True,  # or the SDK drops the cost, which is OpenRouter's own
                    # OpenRouter's own field: it tries these in order.
                    extra_body={"models": [model for model in models if model]},
                ),
                mcp_servers=[tools],
            )
            result = Runner.run_streamed(
                agent,
                [*earlier, question],
                context=earlier,  # for check_confirmation; the model does not see it
                max_turns=MAX_MODEL_CALLS,  # the SDK calls each model call a turn
                # If the model asks for several Tool calls anyway, they still run one by one.
                run_config=RunConfig(
                    tool_execution=ToolExecutionConfig(max_function_tool_concurrency=1)
                ),
            )
            stream = result.stream_events()
            calls: dict[str, dict[str, Any]] = {}
            try:
                async for event in stream:
                    if event.type == "raw_response_event":
                        if event.data.type == "response.output_text.delta":
                            yield {"type": "text", "text": event.data.delta}
                    elif event.type != "run_item_stream_event":
                        continue
                    elif event.name == "tool_called":
                        item = to_item(event.item)
                        calls[item["call_id"]] = item  # saved below, together with its result
                        yield to_event(item)
                    elif event.name == "tool_output":
                        item = to_item(event.item)
                        await save([calls[item["call_id"]], item])
                        yield to_event(item)
                    elif event.name == "message_output_created":
                        await save([to_item(event.item)])  # its text was already sent, in pieces
            finally:
                # Also runs when the caller has gone. Without cancel, the model would go on alone.
                result.cancel()
                await stream.aclose()  # waits until it has stopped

        usage = result.context_wrapper.usage
        yield {
            "type": "done",
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "seconds": round(time.monotonic() - started, 2),
            "cost": total_cost([response.raw_usage for response in result.raw_responses]),
        }
    except MaxTurnsExceeded:
        yield {"type": "error", "message": TOO_MANY_STEPS}
    except Exception:
        # The details are for the log only. They can hold addresses and answers of other servers.
        logger.exception("A Turn failed")
        yield {"type": "error", "message": FAILED}
