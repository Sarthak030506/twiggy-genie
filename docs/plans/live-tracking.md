# Live tracking: implementation plan

**No Design Record.** Planned from [`docs/DECISIONS.md`](../DECISIONS.md), "Live tracking". This file adds no
decisions. "Decision 3" below means row 3 of that table.

Completing this plan puts an Order Card in the chat that follows an Order by itself. It covers G3. There is no
migration, no new dependency, and no change to a Tool, a contract endpoint, a Guardrail or the Simulator.

Each step ends with the check or the web check, whichever covers its files, and one local commit.

---

## Steps

### ✅ 1. Commit this plan

**Proves:** nothing yet; it puts the plan and its decisions in the history.

**Files**
- create `docs/plans/live-tracking.md`
- modify `docs/DECISIONS.md`, `CONTEXT.md`

**Verify:** the staged diff holds only these three files.

**Blocked by:** none

### ✅ 2. Follow one Order in the service

**Proves:** one loop gives an Order each time its Order Status changes, and then stops.

**Files**
- modify `apps/backend/app/services/orders.py`
- test `apps/backend/tests/test_orders_service.py`

**Build:** `follow_order(customer_id, order_id)`, an async generator of `OrderView` (decisions 3 and 4). Each
round opens a session with `open_session()`, reads the row with `find_order()`, works out `current_status()`, and
calls `build_order_view()` only if the Order Status is new. The session is closed before the `yield` and before
`await asyncio.sleep(CHECK_SECONDS)`. `CHECK_SECONDS = 2` is a constant at the top of the file.

**Verify:** the check. The tests set `CHECK_SECONDS` to 0 and move `placed_at` back, so none of them waits. Tests:
the first Order comes at once; an unchanged Order Status sends nothing; each new one is sent once; the generator
ends after `DELIVERED` and after `CANCELLED`; a cancel between two rounds is seen; no session is open during a
`yield` or a wait; another Customer's Order raises `UnknownOrderError`.

**Blocked by:** step 1

### ✅ 3. Add `GET /api/orders/{order_id}/events`

**Status:** built, and followed with `curl -N` at speed 10. An Order with an ETA of 15 minutes gave its five events
within 2 seconds of their times. With 20 streams open, `GET /api/cart` took 15 ms at most. Ctrl+C does not stop the
server while a stream is open: uvicorn waits until the caller leaves. By its code a second Ctrl+C stops it at once; that
was not tried.

**Proves:** a caller with a Bearer Token gets each change pushed over one open connection.

**Files**
- modify `apps/backend/app/api/routes/orders.py`
- modify `apps/backend/tests/conftest.py`: the test's own session also for the new stream
- test `apps/backend/tests/test_order_routes.py`

**Build:** the route returns an `EventSourceResponse` that sends each `OrderView` as the event `order`. A
dependency identifies the caller with `get_caller`, not `get_customer_id`, and reads the Order once in a short
session of its own, so that a 401 or 404 is sent before the stream starts.

**Verify:** the check. Tests: 401 without a token; 404 for an unknown id, for a text that is not an id, and for
another Customer's Order; a delivered Order gives one event and the stream ends; the first event is sent while
the stream is still open; the loop stops when the caller leaves. Then, against the running server at
`SIMULATOR_SPEED=10`: `curl -N` shows an Order from `PLACED` to `DELIVERED`; with 20 of these streams open,
`GET /api/cart` still answers at once; and note whether Ctrl+C stops the server while a stream is open.

**Blocked by:** step 2

### ✅ 4. Read the Order's stream on the website

**Proves:** the page can follow and cancel an Order, and knows which card belongs to which call.

**Files**
- create `apps/web/src/orderCard.ts`
- modify `apps/web/src/api.ts`, `apps/web/src/stream.ts`, `apps/web/src/types.ts`
- test `apps/web/src/orderCard.test.ts`, `apps/web/src/stream.test.ts`

**Build:** a type `Order` and the event `order`. In `api.ts`, `followOrder(orderId, signal)` uses `readEvents`,
and `cancelOrder(orderId)` calls the REST endpoint; `request()` passes the signal to `fetch`. In `orderCard.ts`,
`findOrderId(items, callId)` applies decision 7, and `orderSteps(status)` gives the messages of decision 2, each
marked as reached, current or still to come.

**Verify:** the web check. Tests: a placed Order gives its id; `CONFIRMATION_USED` gives the id it carries; a
second call that returns the same Order gives none; any other refusal, a mistake in the call and a call without a
result give none; the steps for each of the six Order Statuses; an `order` event is read from the stream.

**Blocked by:** step 3

### ✅ 5. Add the Order Card

**Status:** built. A script checked every case below in Chrome on a laptop, at speed 10, with a scripted model and a
throwaway database. Each step came within 2 seconds of its time, a cancel in the chat reached the card in under 2
seconds, and there were no console errors. Still to be looked at by a person: whether the card is clear and pleasant
to watch, and what a real screen reader says.

**Proves:** a Customer sees their Order move in the chat, and can cancel it there.

**Files**
- create `apps/web/src/components/OrderCard.tsx`
- modify `apps/web/src/components/Messages.tsx`

**Build:** with the `frontend-design` and `vercel-react-best-practices` Skills. `Messages` draws an `OrderCard`
under a `place_order` call for which `findOrderId` gives an id. The card opens the stream in an effect and aborts
it when it leaves the page. It connects again as in decision 5, but not after `DELIVERED`, `CANCELLED`, a 401 or a
404. It shows the Restaurant, the total, the steps and the button of decision 6. A refused cancel shows the
server's message. Each new message is also read out by a screen reader.

**Verify:** the web check. ⚠ **a person must**, in a browser with `SIMULATOR_SPEED=10`: place an Order and watch
every step arrive without touching the page; cancel another one with the button; cancel a third with "cancel it" in
the chat, and see its card change; refresh in the middle of an Order; open an old chat with a delivered one.

**Blocked by:** step 4

### ✅ 6. Harden and polish the card

**Status:** built. A script went through every state below in Chrome, with a scripted model: at 360px, at the size of
200% zoom, and with Tab and Enter only. When the server stops, the built site says so at once and goes on by itself
when it is back. Behind Vite's dev server it takes 40 seconds, because its proxy hides the lost connection. Still to
be looked at by a person: a real phone, a real screen reader, and the browser's own zoom.

**Proves:** the card also works when something goes wrong, and on a phone.

**Files**
- modify `apps/web/src/components/OrderCard.tsx`, and `apps/web/src/components/Messages.tsx` if needed

**Build:** the `harden`, `polish` and `web-design-guidelines` lists: the server stopped and started again during an
Order, a double click on "Cancel Order", a cancel that comes too late, a stream that opens while Genie answers, two
Orders on the way in one chat, an expired token, and a long Restaurant name.

**Verify:** the web check. ⚠ **a person must**, in a browser: go through these states, with the keyboard only, at
360px and at 200% zoom.

**Blocked by:** step 5

### ✅ 7. Make Genie look before it answers

**Proves:** the prompt holds the rule of decision 8.

**Files**
- modify `apps/backend/app/agent/prompt.py`
- test `apps/backend/tests/test_prompt.py`

**Build:** one short rule in the prompt: call `track_order` before saying where an Order is or whether it was
cancelled, even if the Conversation already holds an answer.

**Verify:** the check. How a real model follows it: step 8.

**Blocked by:** step 1

### ✅ 8. ⚠ Hold real chats, then run the full Eval

**Status:** done by a script, on a throwaway local database. Both chats below went as expected with the final wording.
The chats changed the wording three times: see "After live tracking was added" in the README. The Eval gave 40 of 40
and no Constraint Violation, for $0.231. The replies are for the author to read.

**Proves:** the real model follows the new rule, and the 40 Intents still work.

**Files**
- create the run's file in `evals/`

**Build:** ⚠ **a person must** agree to the cost, about $0.23 for the Eval with Claude Haiku 5.5 and a little for
the chats. The chats, on the laptop:

| Chat | Expected |
|---|---|
| place an Order, cancel it with the button, then "where's my food?" | calls `track_order`, and says that it was cancelled |
| place an Order, ask where it is, wait for the next message on the card, ask again | calls `track_order` both times, and the second answer matches the card |

**Verify:** ⚠ **a person must** read the replies and every failure of the Eval. Task Success is compared with the
last full run, and there is no Constraint Violation.

**Blocked by:** steps 6 and 7

### ✅ 9. Document live tracking

**Proves:** the docs match what the site does.

**Files**
- modify `README.md`: the stream and its event under "Placing and following an Order"; the times of each Order
  Status at speed 10, with a note that a new setup runs at 5; `SIMULATOR_SPEED` in the Northflank table; the Order
  Card under "The website"
- modify `docs/design/orders.md`: decision 7 points to "Live tracking", decision 9

**Verify:** the `curl` command in the README works as written against the running server.

**Blocked by:** step 8

### ✅ 10. ⚠ Put it on the live link

**Status:** done together with step 10 of [`order-updates.md`](order-updates.md).

**Proves:** the Order Card moves on the public site, through Vercel and Northflank.

**Files:** none

**Build:** `/land` first. ⚠ **a person must** set `SIMULATOR_SPEED` to `10` in Northflank, and agree to one push of
`main`, which deploys.

**Verify:** ⚠ **a person must**, on the live site: place an Order with a long ETA and watch it until it is
delivered. Each message must arrive on time, and not several at once. Look in the browser's network tab whether the
stream is cut on the way, and that the card then goes on. Cancel a second Order with the button.

**Blocked by:** step 9

---

## A person must run

- [ ] Set `SIMULATOR_SPEED=10` in `apps/backend/.env` and restart the app: before step 5
- [ ] Watch and cancel Orders in a browser: step 5
- [ ] Go through the failure states, with the keyboard, at 360px and at 200% zoom: step 6
- [ ] Agree to the cost of the chats and the full Eval, and read the results: step 8
- [ ] Set `SIMULATOR_SPEED` to `10` in Northflank and agree to the push: step 10
- [ ] Follow an Order to the end on the live site: step 10

## Not in this plan

- **A change to the Simulator, its default speed or `.env.example`:** decision 9.
- **A card under `track_order`, or for Orders placed by another MCP Client:** decision 7.
- **Browser notifications while the page is closed:** not part of G3.
- **The status table and the AI usage log:** `/land`.
- **The bonuses:** their own slices.
