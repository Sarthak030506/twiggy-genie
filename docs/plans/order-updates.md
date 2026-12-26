# Order Updates: implementation plan

**No Design Record.** Planned from [`docs/DECISIONS.md`](../DECISIONS.md), "Live tracking". This file adds no
decisions. "Decision 7" below means row 7 of that table.

Completing this plan moves the Order Card from the chat to the panel with the Cart, and puts an Order Update in the
chat for each new Order Status. It extends G3. There is no migration, no new dependency, and no change to a Tool, a
contract endpoint, a Guardrail or Genie's prompt.

Each step ends with the check or the web check, whichever covers its files, and one local commit.

---

## Steps

### ✅ 1. Commit this plan

**Proves:** nothing yet; it puts the plan and its decisions in the history.

**Files**
- create `docs/plans/order-updates.md`
- modify `docs/DECISIONS.md`, `CONTEXT.md`

**Verify:** the staged diff holds only these three files.

**Blocked by:** none

### ✅ 2. Work out when each Order Status started

**Proves:** the Simulator gives the past of an Order, and it agrees with `order_status()`.

**Files**
- modify `apps/backend/app/services/simulator.py`
- test `apps/backend/tests/test_simulator.py`

**Build:** `status_times(placed_at, eta_minutes, cancelled_at, now, speed)` returns the Order Statuses after `PLACED`
that have started by `now`, the oldest first, each with its time. It uses `STARTS_AT`. For a cancelled Order it stops
at `cancelled_at` and ends with `CANCELLED`.

**Verify:** the check. Tests: a new Order gives none; a delivered one gives four, at 10, 30, 60 and 100 percent of the
ETA; speed 10 divides the times by ten; an Order cancelled while `ACCEPTED` gives `ACCEPTED` and `CANCELLED`, and
nothing later; at each returned time `order_status()` gives that same Order Status.

**Blocked by:** step 1

### ✅ 3. Put the Order Updates into a Conversation that is read

**Proves:** `GET /api/conversations/{conversation_id}` gives the Order Updates in the right places, and Genie never
gets them.

**Files**
- modify `apps/backend/app/services/orders.py`: the Order Updates of some of a Customer's Orders
- modify `apps/backend/app/services/conversations.py`: the saved items together with their `created_at`
- modify `apps/backend/app/api/schemas/chat.py`: `OrderUpdateOut`, the fifth shape of a message
- create `apps/backend/app/agent/history.py`: reads a Conversation and merges the two
- modify `apps/backend/app/api/routes/chat.py`
- test `apps/backend/tests/test_orders_service.py`, `apps/backend/tests/test_chat_routes.py`

**Build:** an Order Update is `{type: "order_update", order_id, restaurant_name, status, at}`. The Orders are those
whose id is in a result of `place_order` in this Conversation (decision 11). The updates are merged with the saved
items by time (decision 10), and never stand before the result that returned their Order. `load_items()`, which Genie
uses, stays as it is.

**Verify:** the check. Tests: an Order that has been delivered gives four updates in order; a message sent between two
of them stands between them; no update stands between a Tool call and its result; two results with the same Order give
its updates once; a Conversation without an Order is unchanged; another Conversation of the same Customer has none; an
id of another Customer's Order gives none; `load_items()` still returns only the saved items. Then a real request
against the running server.

**Blocked by:** step 2

### ✅ 4. Add `GET /api/orders`

**Proves:** the site can ask which Orders are on the way.

**Files**
- modify `apps/backend/app/api/routes/orders.py`
- test `apps/backend/tests/test_order_routes.py`

**Build:** a route that returns `track_orders()` for the Customer of the Bearer Token: every Order on the way, the
newest first, or only the latest if none is.

**Verify:** the check. Tests: 401 without a token; an empty list for a new Customer; two Orders on the way, the newest
first; another Customer's Orders are absent. Then a real request against the running server.

**Blocked by:** step 1

### ✅ 5. Read both on the website

**Proves:** the page has the data and the words, before anything is drawn.

**Files**
- modify `apps/web/src/types.ts`, `apps/web/src/api.ts`, `apps/web/src/orderCard.ts`, `apps/web/src/format.ts`
- test `apps/web/src/orderCard.test.ts`, `apps/web/src/format.test.ts`

**Build:** the type `OrderUpdate` joins `ChatItem`, and `getOrders()` calls the new route. In `orderCard.ts`:
`mergeOrders(shown, loaded)` keeps the cards already shown and adds only Orders on the way (decision 7);
`updateText(update)` gives the line of decision 13, with its time; `barText(orders, cart)` gives the words of the bar on
a phone (decision 14).

**Verify:** the web check. Tests: a delivered Order from the server gets no card, but one already shown stays; no Order
appears twice; the newest comes first; the line for each of the five Order Statuses; the bar with an empty Cart, with a
filled one, with no Order, and with two.

**Blocked by:** steps 3 and 4

### ✅ 6. Move the Order Card to the panel

**Status:** built. A script checked every case below in Chrome, at 1280px and 360px, with a scripted model, a throwaway
database and speed 60. There were no console errors.

**Proves:** a Customer sees every Order on the way beside the chat, on a laptop and on a phone.

**Files**
- create `apps/web/src/useOrders.ts`
- modify `apps/web/src/components/OrderCard.tsx`, `apps/web/src/components/Messages.tsx`,
  `apps/web/src/pages/ChatPage.tsx`
- modify `apps/web/src/orderCard.ts`, `apps/web/src/orderCard.test.ts`: `findOrderId` goes

**Build:** with the `frontend-design` and `vercel-react-best-practices` Skills. The hook holds the Orders and follows
each one, with the stream code that `OrderCard` has now. The panel is drawn twice, in the sidebar and in the dialog, so
the hook runs once in `ChatPage` and the card only draws what it is given. That also holds for the text for screen
readers. `ChatPage` loads the Orders with the page and after each Turn; if that fails, the chat still loads. The bar on a
phone uses `barText`.

**Verify:** the web check. Then in a browser at `SIMULATOR_SPEED=10`, with one stream for each Order in the network
tab: place an Order and see its card at once; "New chat" keeps it; refresh keeps it; after `DELIVERED` it stays, and a
refresh removes it; cancel with the button; place one over `/mcp` and see it after a refresh; the bar and the dialog at
360px.

**Blocked by:** step 5

### ✅ 7. Show the Order Updates in the chat

**Status:** built, and checked in the same way, together with an answer that comes 2.5 seconds late. Left for step 8:
after "cancel it" in the chat, the line "Order cancelled" stands above the line of the Tool call that cancelled it.

**Proves:** the chat gets a line for each new Order Status, and looks the same after a refresh.

**Files**
- create `apps/web/src/components/OrderUpdateLine.tsx`
- modify `apps/web/src/components/Messages.tsx`, `apps/web/src/pages/ChatPage.tsx`, `apps/web/src/useOrders.ts`

**Build:** `Messages` draws an `order_update` as in decision 13. When `useOrders` sees a new Order Status, `ChatPage`
loads the open Conversation again (decision 12). During a Turn it only notes that this is needed, and does it when the
Turn has ended. An answer is dropped if a Turn has started or another chat was opened since the request, so it can never
remove a message that was just sent. The chat scrolls down only if the Customer was at the bottom.

**Verify:** the web check. Then in a browser at `SIMULATOR_SPEED=10`: all four lines arrive without touching the page;
refresh gives the same lines in the same places; close the page during an Order, open it after `DELIVERED`, and nothing
is missing; send a message just as an Order Status changes, and neither the message nor the reply is cut; in a new chat
the card moves and no line appears; a cancelled Order keeps its earlier lines.

**Blocked by:** step 6

### ✅ 8. Harden and polish

**Status:** built. A script went through every state below in Chrome, with a scripted model. Two things were fixed: a
cancel by Genie now stands below its Tool call, and "Open Cart" scrolls past the Orders to the Cart. The longest
Restaurant name in the dataset has 19 characters, so the bar on a phone stays one line. Still to be looked at by a
person: a real phone and a real screen reader.

**Proves:** it also works when something goes wrong, and is pleasant to look at.

**Files**
- modify the files of steps 6 and 7 as needed

**Build:** the `harden`, `polish` and `web-design-guidelines` lists: the server stopped and started again during an
Order; `GET /api/orders` answering with an error; two Orders on the way above a full Cart; a double click on "Cancel
Order"; a cancel that comes too late; an expired token; a long Restaurant name.

**Verify:** the web check. ⚠ **a person must**, in a browser: watch one Order from start to end on a laptop, look at
the bar and the dialog on a real phone or at 360px, and say whether it is clear.

**Blocked by:** step 7

### ✅ 9. Document it

**Proves:** the docs match what the site does.

**Files**
- modify `README.md`: the Order Card and the Order Updates under "The website"; `GET /api/orders` under "Placing and
  following an Order"; the new message under "Chatting with Genie"; the row of G3
- modify `docs/design/genie.md`, section 4, and `docs/design/web-chat.md`: the fifth shape, with a pointer to
  "Live tracking"
- modify `docs/design/orders.md`: the new route

**Verify:** each new `curl` command in the README works as written against the running server.

**Blocked by:** step 8

### ✅ 10. ⚠ Put it on the live link

**Status:** pushed on 27 Dec 2026, and both deploys succeeded. The author tried it on the live site and it works.

**Proves:** the panel and the Order Updates work on the public site, through Vercel and Northflank.

**Files:** none

**Build:** `/land` first. ⚠ **a person must** check that `SIMULATOR_SPEED` is `10` in Northflank, and agree to one push
of `main`, which deploys both parts.

**Verify:** ⚠ **a person must**, once both deploys are done: place an Order on the live site and watch the card and the
lines until it is delivered, then refresh. Cancel a second Order with the button. This also covers step 10 of
[`live-tracking.md`](live-tracking.md).

**Blocked by:** step 9

---

## A person must run

- [ ] Watch an Order on a laptop, and look at the bar and the dialog on a phone: step 8
- [x] Check `SIMULATOR_SPEED` in Northflank and agree to the push: step 10
- [x] Follow one Order and cancel another on the live site: step 10

## Not in this plan

- **A table or a row for Order Updates:** decision 10.
- **Order Updates in Genie's history:** decision 13. Genie still calls `track_order` (decision 8).
- **An Eval run:** neither the prompt nor a Tool changes.
- **Browser notifications while the page is closed:** not part of G3.
- **The status table and the AI usage log:** `/land`.
