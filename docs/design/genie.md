# Genie: design record

Genie's backend: the agent loop, its prompt, the stored Conversation, and `POST /api/chat`, which streams
each Turn. Covers M4 and the server half of G1. It does not include the React app, the Eval script,
Preference Memory (G2) or live tracking (G3). It adds two tables, so it needs a migration. Grilled on
25 Dec 2026.

The library (OpenAI Agents SDK), the model provider (OpenRouter), and Genie's use of our own `/mcp` were
settled in `docs/DECISIONS.md`. The behaviour of the SDK described below was checked on
`openai-agents` 0.30.0 with `mcp` 2.4.1, against a fake model. No real model has been called yet.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | Genie may call `place_order` only with a Confirmation ID that `preview_order` returned in an earlier Turn of the same Conversation. Code checks this before the call leaves Genie. | A valid Confirmation ID proves that a preview was made, not that the Customer saw it: a model could preview and place in one Turn. With this check, the Customer has always written something after the preview. A prompt alone would work almost every time, and the failure is an Order nobody agreed to. |
| 2 | Whether the Customer's reply means yes is judged by the model, not by code. | A list of words would refuse "haan kar do" and accept "yes, but make it two". A button alone would ignore a typed "yes", which the brief asks for. The cost is that code cannot stop a model that reads "wait" as yes. If the Cart changed after the preview, `CART_CHANGED` still refuses the Order. |
| 3 | Genie may send `acknowledge_high_value` as true only if `place_order` was refused with `HIGH_VALUE_NOT_ACKNOWLEDGED` for that Confirmation ID in an earlier Turn. | The service cannot tell whether the Customer was asked (`orders.md` decision 1), so Genie could set the flag after one yes. The cost is that a Customer who writes "yes, and I know it is above 2,000" is asked once more. |
| 4 | Both checks live in `app/agent/`, not in `app/services/`. They are not Guardrails. | They need a Conversation, and an outside MCP Client has none that we can see. The rules that protect every caller stay in the services: Genie passes through them as well. |
| 5 | A Conversation stores everything: Customer messages, replies, Tool calls and Tool results. All of it is sent to the model each Turn. | "Swap the paneer for something less spicy" needs the Dish ids from an earlier Tool result, and decision 3 needs the earlier refusal. Storing only text would lose both. The cost is more model tokens per Turn; the Evals will show how many. |
| 6 | The two tables are our own, and not the SDK's session store. | They go through Alembic like every other table, and loading them is one query. |
| 7 | Genie acts if a message gives anything to search for, and asks only if it does not. It never asks two clarifying questions in a row. | Acting is safe because nothing is ordered without a yes, and a real Order Preview is easier to correct than a list of questions is to answer. This rule is in the prompt, because it is about language, and the Evals measure it. |
| 8 | `POST /api/chat` streams six event types of our own, and not the SDK's. | The React app and the Eval script both depend on them. Changing the SDK or the model then changes neither. |
| 9 | If the connection drops or the model fails, the Turn stops and what is finished is kept. A Tool call is saved together with its result. | A model provider can refuse a history that holds a Tool call without its result, and every later Turn would then fail. An Order already placed is in the database, and `track_order` finds it. |
| 10 | A Conversation runs one Turn at a time. A second gets a 409. | A double click on Send would mix the messages of two Turns. |
| 11 | A Turn may call the model 12 times. | It stops a model that loops on Tools. A normal Turn needs about four: search, add, preview, reply. |
| 12 | There is no limit on messages per caller, message length, Conversation length or daily spending. | The judges must be able to test freely. The accepted risk is that one person can use up the OpenRouter credit, and Genie then stops for everyone. REST and `/mcp` would keep working. |

## 1. The Conversation

```python
class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID]            # primary key
    customer_id: Mapped[uuid.UUID]   # foreign key to customers, indexed
    created_at: Mapped[datetime]


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int]                  # counts up, so it also gives the order
    conversation_id: Mapped[uuid.UUID]   # foreign key to conversations, indexed
    item: Mapped[dict[str, Any]]     # JSONB, in the form the SDK takes as input
    created_at: Mapped[datetime]
```

One row is one item: a Customer message, a reply, a Tool call or a Tool result. The Cart is not copied
here. Genie reads it with `view_cart`, so an old message cannot disagree with it.

The Customer's message is saved before the model is called. Another Customer's Conversation gives the
same 404 as one that does not exist.

## 2. The two checks before `place_order`

```python
def refuse_place_order(earlier: list[dict], arguments: dict) -> dict | None:
    """`earlier` holds the items saved before this Turn. None lets the call through."""
```

| Code | When | Genie is told to |
|---|---|---|
| `PREVIEW_NOT_SEEN` | no `preview_order` result in `earlier` has this Confirmation ID | show the preview and wait for a reply |
| `HIGH_VALUE_NOT_ASKED` | the flag is true, and `earlier` has no `HIGH_VALUE_NOT_ACKNOWLEDGED` refusal for this Confirmation ID | place without the flag first, then ask about the amount |

Items of the current Turn are never in `earlier`, and that is the whole check: it reads no wording and no
clock. The SDK runs it as a tool input guardrail on the MCP connection. A refused call never reaches
`/mcp`, and the model gets the code and a message in the same shape as a service's refusal.

An Order above Rs 2,000 therefore takes three Turns: preview; first yes, which is refused, so Genie asks
about the amount; second yes, with the flag.

## 3. Ask or act

| Customer says | Genie |
|---|---|
| "something spicy under 300", "a light jain lunch" | acts: searches, adds the best match, shows the Order Preview, names one or two alternatives and asks for a yes |
| "something nice" | asks what they are in the mood for |
| "make it two", Cart empty | asks: two of what? |
| "make it two", one Dish in the Cart | acts: changes the quantity and previews again |
| "prawn curry", with a shellfish Allergen | says why not and offers an alternative, without adding it |
| "a burger", which nobody sells | says so, offers one or two real Dishes with prices, and asks which one and how many; nothing is added and there is no Order Preview until the Customer agrees |
| "yes, the fried rice", after such an offer | acts: adds 1, because no number was given, and shows the Order Preview |
| a Dish from another Restaurant, Cart not empty | asks before it replaces the Cart |

The prompt also holds the Customer's Diet, Allergens, Budget and city, read from the Profile at the start
of each Turn, so Genie never asks for them. A limit in the request, such as "under 300", is for the whole
Cart, as in the Intents' `max_total`; the search filter `max_price` is for one Dish.

## 4. Endpoints

Neither is part of the fixed contract. Both need a Bearer Token.

| Endpoint | Does |
|---|---|
| `POST /api/chat` | runs one Turn; the body has `message` and an optional `conversation_id`; without one, a new Conversation starts |
| `GET /api/conversations/{conversation_id}` | the saved Conversation, so the page can be drawn again after a refresh. Its Order Updates are not saved but worked out: see "Live tracking" in `docs/DECISIONS.md`, decisions 10 and 11 |

| Event | Carries |
|---|---|
| `conversation` | `conversation_id`; always first |
| `text` | `text`, a piece of the reply |
| `tool_call` | `call_id`, `name`, `arguments` |
| `tool_result` | `call_id`, `result`, `refused` |
| `done` | `input_tokens`, `output_tokens`, `seconds`, `cost`; the last event of a Turn that worked. `cost` is what OpenRouter reports for the Turn, and null if it reports none |
| `error` | `message`, safe to show; the last event of one that did not |

A bad token, an unknown Conversation and a second Turn give 401, 404 and 409 before the stream starts.
Once it has started the status is already 200, so a later failure can only be an `error` event.

A browser's `EventSource` cannot send a POST or a Bearer Token, so the React app reads the stream with
`fetch`. The token stays out of the URL.

## 5. The model and `/mcp`

Genie talks to OpenRouter through the SDK's Chat Completions model, with `LLM_BASE_URL`, `LLM_API_KEY` and
`LLM_MODEL`. The SDK has no fallback of its own. OpenRouter has one: a list called `models` in the request,
which holds `LLM_MODEL` and then `LLM_FALLBACK_MODEL`. The SDK's tracing is off, because it would send
Conversations to OpenAI.

Genie connects to `MCP_URL`, by default `http://127.0.0.1:8000/mcp`, which is this same server, and sends
the Bearer Token that came with the chat request. It is one Customer's connection, opened for one Turn.

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/models/conversation.py`, and a migration | the two tables |
| `apps/backend/app/services/conversations.py` | start, load and add to a Conversation; all the SQL |
| `apps/backend/app/agent/prompt.py` | the prompt, with the Profile filled in |
| `apps/backend/app/agent/confirmation.py` | `refuse_place_order` |
| `apps/backend/app/agent/genie.py` | one Turn: the model, the MCP connection, and SDK events turned into ours |
| `apps/backend/app/api/routes/chat.py`, `app/api/schemas/chat.py` | the endpoints and shapes above |
| `apps/backend/app/core/settings.py`, `.env.example` | `LLM_FALLBACK_MODEL`, `MCP_URL` |

## Testing

pytest never calls a model, so a scripted fake stands in for it. It proves: a preview and `place_order` in
one Turn make no Order, and in two Turns they make one; an invented Confirmation ID is stopped; the flag is
stopped until the earlier refusal exists, and the three Turns of section 2 end in an Order; a model that
fails after a Tool call leaves a history the next Turn can use; the 13th model call ends in an `error`
event; a second Turn at the same time gets a 409, and the next one after that works; one Customer cannot
read or continue another's Conversation; the events come in the order of section 4.

It does not prove that a real model asks well, reads "yes" correctly or follows the prompt. That is for
the Evals. A person checks the stream on the live link.

## Open

- **An Allergen that is in the message but not on the Profile.** The Guardrails know only the Profile. The
  prompt can tell Genie to check the Allergens that `get_menu` shows, but nothing in code enforces it.
- **The exact OpenRouter names** of Claude Haiku 5.5 and GPT-6 Luna, and whether both accept
  `parallel_tool_calls: false`. The first real call shows it.
- **Whether the stream arrives in pieces** through Northflank and Vercel, or in one block at the end.

## Traps

- **The MCP connection gives up after 5 seconds.** That is the SDK's default, and a Neon database that has
  gone to sleep can take longer to answer. The timeout is set higher.
- **A Turn can hold a database connection for its whole length.** With `Depends(get_session)`, a few slow
  chats would use up the pool, and REST and `/mcp` would wait. The session behind `get_customer_id` stays
  open just as long: FastAPI closes it only after the stream ends (checked on 0.168.4). The chat route
  opens a short session for each read or save, and for finding the Customer too.
- **A dropped connection can leave the Conversation locked.** The mark that a Turn is running must be
  cleared however the Turn ends, or every later message gets a 409. It is kept in memory, so it relies on
  the one server process that `docs/DECISIONS.md` already requires.
- **Broken JSON in a Tool call's arguments is saved with it.** The SDK answers the model with an error and
  goes on, but the provider may refuse that text when it is sent again. Such arguments are saved as `{}`.
  The check in section 2 must also not crash on them.
- **A Tool result has two shapes.** From `/mcp` it is a list with one text part; from the check in section 2
  it is plain text. Code that reads `earlier` must accept both.
- **With no API key set, the OpenAI library looks for `OPENAI_API_KEY`.** On a laptop that has one, it would
  be sent to OpenRouter. An empty `LLM_API_KEY` must stop the Turn with a clear error.
- **Genie calls `/mcp` by the name `127.0.0.1:8000`.** `MCP_ALLOWED_HOSTS` must allow it on the live server
  too. A list with only the public hostname gives a 421, and every Turn ends in `error`.
- **Closing the SDK's stream does not stop the model.** It waits until the whole run has finished, Tool calls
  included. The run must be cancelled first.
- **The SDK drops waiting events when the model fails.** No Tool result is lost, only because the SDK calls the
  model again after its earlier events were taken. A test holds this, in case a new version changes it.
- **One Conversation id has several spellings.** Postgres reads an id in capitals as the same id. The mark that a
  Turn is running uses the id as the database gives it, or capitals would get past the 409.
