# Orders: implementation plan

**Design Record:** [`docs/design/orders.md`](../design/orders.md). This file adds no decisions.

Completing this plan lets a Customer preview their Cart, place an Order with a Confirmation ID, follow it
and cancel it over REST. It covers the Order half of M2, and the Confirmation ID and High-Value
Guardrails of M5 in the services. No migration and no new dependency is involved. Each step ends with the
check green and one local commit. Nothing is pushed.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design and plan are in git history before the code that follows them.

**Files**
- commit `CONTEXT.md`, `docs/design/orders.md`, `docs/plans/orders.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these three files and no secret.

**Blocked by:** none

### ✅ 2. Add the Simulator

**Proves:** the Order Status follows from the times, the ETA and the speed, and nothing else.

**Files**
- create `apps/backend/app/services/simulator.py`
- modify `apps/backend/app/core/settings.py`: `simulator_speed`
- modify `.env.example`: `SIMULATOR_SPEED`
- test `apps/backend/tests/test_simulator.py`

**Build:** `order_status()` and the shares from design section 3. It reads neither the clock nor the
settings: both arrive as arguments.

**Verify:** the check. Tests:
- for a 35-minute ETA at speed 5, each Order Status at its exact starting moment and one second before:
  42, 126, 252 and 420 seconds;
- the same ETA at speed 1 is `PREPARING` from 10 minutes 30 seconds;
- long after the ETA it is still `DELIVERED`;
- a cancelled Order is `CANCELLED`, also long after the ETA;
- a speed of 0 in the settings is refused.

**Blocked by:** step 1

### ✅ 3. Add the Order Preview

**Proves:** a Customer gets a Confirmation ID for their exact Cart, and none for a Cart that cannot be
ordered.

**Files**
- create `apps/backend/app/services/orders.py`
- modify `apps/backend/app/services/guardrails.py`: `EMPTY_CART`, the Rs 2,000 threshold, and an optional
  message on `RefusedError`
- test `apps/backend/tests/test_orders_service.py`

**Build:** `preview_order()` and `OrderPreviewView` from design section 1, on top of `view_cart()`. The
frozen items are sorted by Dish id. The function commits before it returns. See design decisions 2 and 4.

**Verify:** the check. Tests:
- the items, total, ETA, address and Restaurant match the Cart, and the saved row holds the same;
- it expires 10 minutes after it was created;
- an empty Cart gives `EMPTY_CART`;
- a Dish blocked after it was added gives its Reason Code, a message with the Dish's name, and no saved
  row;
- a total above the Budget gives `OVER_BUDGET`; a total equal to it, and a Customer with no Budget, do not;
- a total of Rs 2,000 does not need the High-Value Acknowledgement and Rs 2,001 does. The tests change a
  seeded Dish's price to reach these totals;
- the Cart is unchanged.

**Blocked by:** step 1

### ✅ 4. Place an Order with a Confirmation ID

**Proves:** no Order exists without a valid Confirmation ID, and one Confirmation ID gives at most one
Order.

**Files**
- modify `apps/backend/app/services/orders.py`
- modify `apps/backend/app/services/guardrails.py`: `CONFIRMATION_INVALID`, `CONFIRMATION_USED`,
  `CONFIRMATION_EXPIRED`, `ADDRESS_CHANGED`, `CART_CHANGED`, and an optional `order_id` on `RefusedError`
- test `apps/backend/tests/test_orders_service.py`

**Build:** `place_order()` and `OrderView` from design section 2, with its checks in the order given there,
except the High-Value one, which comes in step 5. It uses `lock_cart()` and the Simulator. See design
decision 3 and traps one to four.

**Verify:** the check. Tests:
- the Order and its Order Items match the Order Preview, it is `PLACED`, and the Cart is empty;
- after it, a Dish from another Restaurant is accepted in the Cart;
- `"fake"`, an empty text, a NUL character, an unknown uuid and another Customer's Confirmation ID all give
  `CONFIRMATION_INVALID`;
- a second use gives `CONFIRMATION_USED` with the first Order's id, also after the 10 minutes;
- a preview whose `expires_at` is in the past gives `CONFIRMATION_EXPIRED`;
- a changed quantity, an added Dish, a removed Dish and a changed price each give `CART_CHANGED`;
- a Cart changed and changed back still works, and so does the older of two previews;
- a new Address in the same city gives `ADDRESS_CHANGED`;
- an Allergen added, a Diet changed and a Restaurant closed after the preview each give their Reason Code;
- a longer `prep_minutes` after the preview does not refuse the Order, and the Order keeps the preview's
  ETA;
- after every refusal there is no new Order, and the Cart and the Confirmation ID are unchanged.

One more test makes two calls at once with one Confirmation ID, on two real connections: one succeeds and
the other gets `CONFIRMATION_USED`. It commits for real, so it deletes its own rows at the end.

**Blocked by:** steps 2 and 3

### ✅ 5. Require the High-Value Acknowledgement

**Proves:** an Order above Rs 2,000 is not placed without the flag.

**Files**
- modify `apps/backend/app/services/orders.py`
- modify `apps/backend/app/services/guardrails.py`: `HIGH_VALUE_NOT_ACKNOWLEDGED`
- test `apps/backend/tests/test_orders_service.py`

**Build:** the `acknowledge_high_value` argument, checked last. See design decision 1.

**Verify:** the check. Tests: Rs 2,000 is placed without the flag; Rs 2,001 is refused without it, and the
same Confirmation ID then works with it; the flag does nothing for a small Order; with an expired
Confirmation ID and a total of Rs 2,001, the answer is `CONFIRMATION_EXPIRED`.

**Blocked by:** step 4

### ✅ 6. Read and cancel an Order

**Proves:** a Customer can follow and cancel their own Order, only until cooking starts.

**Files**
- modify `apps/backend/app/services/orders.py`
- modify `apps/backend/app/services/guardrails.py`: `TOO_LATE_TO_CANCEL`
- test `apps/backend/tests/test_orders_service.py`

**Build:** `get_order()` and `cancel_order()` from design section 4. An unknown Order raises an error of
its own. See design decisions 5 and 6, and the last trap.

**Verify:** the check. Tests, which move `placed_at` into the past to reach each Order Status:
- reading gives each Order Status, and the items, address, total and ETA of the Order;
- a later price change does not change a past Order;
- `PLACED` and `ACCEPTED` can be cancelled; `PREPARING`, `OUT_FOR_DELIVERY` and `DELIVERED` give
  `TOO_LATE_TO_CANCEL` with the Order Status in the message, and the Order is unchanged;
- cancelling twice succeeds and keeps the first `cancelled_at`;
- the Cart stays empty after a cancel;
- `"fake"`, an unknown uuid and another Customer's Order all give the same error, for both functions.

**Blocked by:** step 4

### ✅ 7. Add the Order endpoints

**Proves:** a caller can preview, place, follow and cancel over HTTP, and a refusal carries its Reason
Code.

**Files**
- create `apps/backend/app/api/schemas/orders.py`: the body for placing an Order, and a refusal with an
  optional `order_id`
- create `apps/backend/app/api/routes/orders.py`
- modify `apps/backend/app/main.py`
- test `apps/backend/tests/test_order_routes.py`

**Build:** the four endpoints from design section 5. The routes turn the services' errors into the status
codes given there. `acknowledge_high_value` is as strict as `replace_cart` in `schemas/cart.py`.

**Verify:** the check. Tests: the whole flow through HTTP, from Cart to cancel; 409 with the Reason Code for
an empty Cart, for `"fake"` as a Confirmation ID and for a second use, which also carries `order_id`; 409
above Rs 2,000 without the flag; 404 for an unknown Order; 422 for a missing `confirmation_id`, a misspelt
field and a flag sent as `"yes"` or `1`; no token gives 401; one Customer's token never reads, places or
cancels another's. Then real requests to a running server on a throwaway Postgres.

**Blocked by:** steps 5 and 6

### ✅ 8. Document Orders in the README

**Proves:** a reader can place and cancel an Order by copying commands.

**Files**
- modify `README.md`: a new section after "Searching and filling a Cart"

**Build:** `curl` commands in the same form as the others, for a preview, placing, reading and cancelling;
what each new Reason Code means; how long each Order Status lasts, that Orders move at 5 times real speed,
and how `SIMULATOR_SPEED` changes it.

**Verify:** run the commands exactly as written against a local server. ⚠ **a person must** run them
against the Neon dev database.

**Blocked by:** step 7

---

## A person must run

- [ ] The Neon dev database must be migrated and seeded, which is still an open item in
      `docs/plans/commerce-services.md`: before the next item.
- [ ] The README's new commands against the Neon dev database: after step 8.

## Not in this plan

- **The Tools `preview_order`, `place_order`, `track_order` and `cancel_order`:** the MCP slice, over these
  services. It also decides whether `track_order` works without an order id.
- **The Trap Script:** the MCP slice, once there is a `/mcp` to attack.
- **Stopping an Order above the Profile's Budget:** open until the organisers answer. See the design's Open
  section.
- **Live tracking (G3) and the website's Order screens:** the web slice, over the endpoints from step 7.
- **A list of past Orders:** the Preference Memory slice (G2).
- **The status table, the AI usage log and the cancellation cutoff in `docs/DECISIONS.md`:** `/land`.
