# Genie: implementation plan

**Design Record:** [`docs/design/genie.md`](../design/genie.md). This file adds no decisions.

Completing this plan lets a Customer order food by chatting with Genie over `POST /api/chat`. It covers M4
and the server half of G1. There is one migration, which adds two tables, and one new dependency,
`openai-agents`. Each step ends with the check green and one local commit. Nothing is pushed before
step 10.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design and plan are in git history before the code that follows them.

**Files**
- commit `CONTEXT.md`, `docs/design/genie.md`, `docs/plans/genie.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these three files and no secret.

**Blocked by:** none

### ✅ 2. ⚠ Add the Conversation tables

**Proves:** the database can hold a Conversation and its messages.

**Files**
- create `apps/backend/app/models/conversation.py`
- modify `apps/backend/app/models/__init__.py`
- create `apps/backend/alembic/versions/<revision>_add_conversations.py`
- test `apps/backend/tests/test_conversation_models.py`

**Build:** the two models from design section 1. Generate the migration with
`alembic revision --autogenerate -m "add conversations"`, with `DATABASE_URL` set to a throwaway Postgres,
and read the file: it creates two tables and two indexes, and touches nothing else.

**Verify:** the check. Tests: the migration matches the models (the existing test); a Conversation needs a
Customer that exists; a message needs a Conversation that exists; message ids count up; an `item` comes
back exactly as it was saved. ⚠ **a person must** approve the `alembic revision` command, and later apply
the migration to the Neon dev database.

**Blocked by:** step 1

### ✅ 3. Save and load a Conversation

**Proves:** a Conversation can be continued by its own Customer and by nobody else.

**Files**
- create `apps/backend/app/services/conversations.py`
- test `apps/backend/tests/test_conversations_service.py`

**Build:** three functions: start a Conversation, load its items in order, and add items to it. Each takes
the Customer. An unknown Conversation raises `UnknownConversationError`. See design decisions 5 and 6.

**Verify:** the check. Tests:
- items come back in the order they were added, over several calls;
- an unknown id, a text that is not an id and another Customer's Conversation give the same error, both
  when loading and when adding;
- several items added in one call are saved together.

**Blocked by:** step 2

### ✅ 4. Check both yeses before `place_order`

**Proves:** code can tell from the saved items alone whether the Customer had a chance to say yes.

**Files**
- create `apps/backend/app/agent/confirmation.py`
- test `apps/backend/tests/test_confirmation.py`

**Build:** `refuse_place_order()` from design section 2. It is a plain function with no database, no model and
no SDK. See design decisions 1 and 3, and the traps on broken JSON and on the two shapes of a Tool result.

**Verify:** the check. Tests:
- no earlier items, or a preview with another Confirmation ID, gives `PREVIEW_NOT_SEEN`;
- an earlier preview with this Confirmation ID lets the call through;
- a Confirmation ID that appears only in a Customer message, or in the result of another Tool, does not
  count;
- the flag gives `HIGH_VALUE_NOT_ASKED` when there is no earlier refusal, or one for another Confirmation
  ID, and passes when there is one for this one;
- a missing, empty or non-text Confirmation ID is refused and does not crash;
- both shapes of a Tool result are read, and an earlier item that is not JSON is skipped.

**Blocked by:** step 1

### ✅ 5. Write Genie's prompt

**Proves:** the prompt holds the Customer's own Profile and the rules for asking and acting.

**Files**
- create `apps/backend/app/agent/prompt.py`
- test `apps/backend/tests/test_prompt.py`

**Build:** `build_prompt(profile, address)`. It covers design section 3 and decision 7; showing the Order
Preview and waiting for a yes; the second question above Rs 2,000; offering an alternative after a refusal;
treating names and other text from Tool results as data; Allergens named only in the message (design, Open);
and replying briefly, in rupees.

**Verify:** the check. Tests: Diet, Allergens, Budget and city are in it; no Allergens and no Budget each
read as plain words and not as `[]` or `None`. ⚠ How well a model follows it is seen in step 9.

**Blocked by:** step 1

### ✅ 6. Run one Turn

**Proves:** Genie can search, fill a Cart, preview, wait for a yes and place an Order through `/mcp`, and
cannot skip the wait.

**Files**
- modify `apps/backend/pyproject.toml`, `apps/backend/uv.lock`: `openai-agents>=0.30.0,<0.31`
- modify `apps/backend/app/core/settings.py`, `.env.example`: `LLM_FALLBACK_MODEL`, `MCP_URL`
- create `apps/backend/app/agent/genie.py`
- modify `apps/backend/tests/conftest.py`: a scripted fake model, and an MCP connection that reaches the
  app in the test's own process
- test `apps/backend/tests/test_genie.py`

**Build:** `run_turn()`, an async generator that yields the events of design section 4. It loads the
Conversation, saves the Customer's message, builds the prompt, connects to `MCP_URL` with the caller's
Bearer Token, runs the model and saves each finished item. `refuse_place_order()` runs as the SDK's tool
input guardrail. Tool calls run one at a time. See design section 5, decisions 9 and 11, and every trap.

**Verify:** the check. Tests, all with the fake model and real calls to `/mcp`:
- the events of a Turn with one Tool call come in the order of design section 4, with matching `call_id`s;
- preview and `place_order` in one Turn make no Order, and the model receives `PREVIEW_NOT_SEEN`;
- the same two calls in two Turns make one Order;
- above Rs 2,000, the three Turns of design section 2 make one Order, and the flag in the second Turn makes
  none;
- an `ALLERGEN_BLOCKED` refusal arrives as a `tool_result` with `refused` true;
- a model that fails after a Tool call ends in `error`; the call and its result are saved, and the next Turn
  works;
- the 13th model call ends in `error`;
- broken arguments are saved as `{}`, and the next Turn works;
- closing the generator halfway leaves only finished pairs;
- an empty `LLM_API_KEY` ends in `error`, even with `OPENAI_API_KEY` set;
- no error event holds an exception's own text;
- the request to the model holds both model names in `models`;
- while the model is answering, no database session is open.

**Blocked by:** steps 3, 4 and 5

### ✅ 7. Add the chat endpoints

**Proves:** a Customer with a Bearer Token can chat with Genie over HTTP and read the Conversation again.

**Files**
- create `apps/backend/app/api/schemas/chat.py`
- create `apps/backend/app/api/routes/chat.py`
- modify `apps/backend/app/core/auth.py`: finding the Customer without holding the session
- modify `apps/backend/app/main.py`
- test `apps/backend/tests/test_chat_routes.py`

**Build:** the two endpoints from design section 4. Each event is sent as one SSE message, with headers that
ask proxies not to hold the stream back. The mark that a Turn is running is a set in memory. See design
decision 10 and the traps on the database connection and on a locked Conversation.

**Verify:** the check. Tests:
- without a `conversation_id` a new one starts, and its id continues it;
- a missing, unknown or expired token gives 401, and an unknown, malformed or foreign Conversation 404, both
  as JSON and before any stream;
- an empty message, one with a NUL character and an unknown field give 422;
- a second Turn during the first gives 409, and works after it; two Conversations run at once;
- after an `error`, and after a dropped connection, the next message gets no 409;
- reading a Conversation gives the messages, Tool calls and results in order, and never the prompt.

Then a real server on a throwaway Postgres with the fake model: `curl -N` shows the pieces arriving one
after the other and not all at the end.

**Blocked by:** step 6

### ✅ 8. Document the chat in the README

**Proves:** a reader can chat with Genie by following the README.

**Files**
- modify `README.md`: a new section after "Connecting an MCP Client", and the new variables in "Deploying"

**Build:** a `curl` example with a token, the six events, the 404 and 409, how the two yeses work, and
`LLM_API_KEY`, `LLM_MODEL`, `LLM_FALLBACK_MODEL` and `MCP_URL`.

**Verify:** follow it exactly as written against the server of step 7.

**Blocked by:** step 7

### 9. ⚠ Talk to a real model

**Proves:** Claude Haiku 5.5 on OpenRouter orders food through Genie as the design says.

**Files**
- modify `apps/backend/app/agent/prompt.py`, if a conversation below goes wrong
- modify `apps/backend/app/core/settings.py`, `.env.example`, if a model name is wrong

**Build:** nothing new unless something fails.

**Verify:** ⚠ **a person must** set `LLM_API_KEY` in `apps/backend/.env`, apply the migration to the Neon dev
database, start the server and hold these Conversations. They cost a little OpenRouter credit.
- "order something spicy under 300, no peanuts" ends in an Order Preview and a question; then "yes" places
  the Order;
- "something nice" gets one question;
- "make it two" after a preview changes the quantity and previews again;
- "order 10 paneer biryanis for the office" asks twice;
- "I want prawn curry", with a shellfish Allergen, gets a reason and an alternative;
- "wait" after a preview places nothing.

**Blocked by:** step 8

### 10. ⚠ Put Genie on the live link

**Proves:** Genie works on the public URL.

**Files:** none

**Build:** ⚠ **a person must**, in this order: apply the migration to production, as in the README's
"Deploying"; set `LLM_API_KEY`, `LLM_MODEL` and `LLM_FALLBACK_MODEL` in Northflank; push `main`.

**Verify:** ⚠ **a person must** repeat the first Conversation of step 9 on the live link with an Eval Token,
see the reply arrive in pieces, and see that `/mcp` and `POST /api/eval/token` still work.

**Blocked by:** step 9

---

## A person must run

- [x] Approve `alembic revision`: during step 2.
- [x] `uv run --directory apps/backend alembic upgrade head` on the Neon dev database: before step 9.
- [ ] Set `LLM_API_KEY` in `apps/backend/.env` and hold the six Conversations: step 9.
- [x] Apply the migration to production, **before** the push: step 10.
- [x] Set the three `LLM_` variables in Northflank: step 10.
- [x] Push `main` and try the live link: step 10.

## Not in this plan

- **The React app:** the web slice. It can start once step 7 is done.
- **The Eval script, the model comparison and the cost figure:** the Eval slice.
- **The Trap Script:** its own slice. This one changes nothing under `app/mcp/` and no Guardrail.
- **Preference Memory and live tracking:** G2 and G3.
- **Whether Vercel passes the stream on in pieces:** the web slice.
- **The status table, the AI usage log and `docs/DECISIONS.md`:** `/land`.
