# Orders: design record

From a Cart to an Order: `preview_order`, `place_order`, reading one Order, `cancel_order` and the
Simulator, as services with thin REST routes over them. Covers the Order half of M2, the confirmation
rule of M3 as far as the services, and the Confirmation ID and High-Value Guardrails of M5. It does not
include the MCP Tools, Genie or live tracking (G3), and it needs no migration: the tables exist already
(`data-models.md`). Grilled on 24 Dec 2026.

What makes a Confirmation ID valid was settled earlier, in ADR `0001`; how a changed Address shows, in
ADR `0002`; that Order Status is worked out and never stored, in ADR `0003`.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | The High-Value Acknowledgement is a flag on `place_order`, `acknowledge_high_value`, false by default. Without it, an Order above Rs 2,000 is refused and the Confirmation ID stays unused. Exactly Rs 2,000 needs no flag. | A caller that does not know the rule is always stopped, and the refusal tells it to ask the Customer. Forcing two separate calls would need a new column and still not prove that a person agreed, since a careless client can call twice as easily as it can set a flag. The cost is that a client can send true at once, without asking. |
| 2 | An Order above the Profile's Budget gets an `OVER_BUDGET` warning in the Order Preview. `place_order` does not block it. | Intent 5 has a Budget of Rs 400, asks for 10 biryanis and expects a second question, not a refusal. The brief calls it a default budget and asks code to enforce only the Rs 2,000 rule. The Customer sees the warning in the preview they say yes to. The cost is a known risk: see Open. |
| 3 | A used Confirmation ID is refused with `CONFIRMATION_USED` and the `order_id` of the Order it produced. | If the first reply is lost, the caller will try again. A bare refusal could lead a model to preview again and order a second meal. Returning the first Order as a success would look, to a test, as if one Confirmation ID worked twice. |
| 4 | A Confirmation ID is valid for 10 minutes. | A Customer may ask someone else before saying yes, and 5 minutes can run out on them. A longer life gains little. Expiry is not the main protection, because everything is checked again at `place_order`; it stops a forgotten yes from ordering much later. |
| 5 | An Order can be cancelled while it is `PLACED` or `ACCEPTED`, not from `PREPARING` on. | Once cooking starts, food is wasted. Allowing only `PLACED` leaves very little time to fix a mistake. Allowing `PREPARING` would cancel finished meals, and there are no refunds or fees to handle that. |
| 6 | Cancelling a cancelled Order returns it unchanged. The Cart is not filled again. | The Customer already has what they asked for and nothing new is created, so a repeated call is harmless. This differs from decision 3, where a repeat could cost a second meal. |
| 7 | Each Order Status starts at a fixed share of the ETA, divided by a speed setting. ~~The live link uses speed 5.~~ It now uses 10: see "Live tracking", decision 9, in `../DECISIONS.md`. | ETAs in the dataset run from about 11 to 72 minutes, so in real time no tester would see an Order arrive. At speed 5 a 35-minute Order takes 7. At 20, an 11-minute one could be cancelled for only 10 seconds, too short for a test that goes through a model. The cost is that Orders arrive sooner than their ETA says, which the README must explain. |
| 8 | The Simulator and the service that reads one Order are part of this slice. | `cancel_order` cannot apply decision 5 without the current Order Status. |
| 9 | Orders have REST routes as well as Tools. | The brief lists orders under the Commerce API, and the whole flow can be tried from `/docs` before the MCP server exists. It is a second way to place an Order but not a weaker one: both call the same service. |

## 1. The Order Preview

```python
CONFIRMATION_MINUTES = 10
HIGH_VALUE_ABOVE = 2000  # whole rupees; exactly 2000 needs no acknowledgement

class OrderPreviewView(BaseModel):
    confirmation_id: uuid.UUID
    expires_at: datetime
    restaurant_name: str
    items: list[OrderItemView]                # dish_id, name, unit_price, quantity
    address: str                              # shown to the Customer, never taken from the caller
    total: int
    eta_minutes: int
    needs_high_value_acknowledgement: bool
    warnings: list[PreviewWarning]            # code and message; today only OVER_BUDGET

async def preview_order(session: AsyncSession, customer_id: uuid.UUID) -> OrderPreviewView: ...
```

An empty Cart, or one holding a blocked Dish, is refused and no Confirmation ID is made. The message
names the blocked Dish. A Customer without a Budget never gets `OVER_BUDGET`. A new preview does not
cancel older ones: each works until it expires, while the Cart still matches it.

## 2. Placing the Order

```python
async def place_order(
    session: AsyncSession, customer_id: uuid.UUID, confirmation_id: str,
    acknowledge_high_value: bool = False,
) -> OrderView: ...
```

It locks the Cart row, then checks in this order. The first failure is the answer, and nothing changes:

| Reason Code | When |
|---|---|
| `CONFIRMATION_INVALID` | not an id at all, unknown, or another Customer's: all three look the same |
| `CONFIRMATION_USED` | an Order came from it already; carries `order_id` |
| `CONFIRMATION_EXPIRED` | `expires_at` has passed |
| `ADDRESS_CHANGED` | the Profile points to a different Address |
| `CART_CHANGED` | the Dishes, quantities, names or prices differ from the frozen copy |
| any code from `find_block` | a Dish became blocked after the preview, or the Restaurant closed |
| `HIGH_VALUE_NOT_ACKNOWLEDGED` | the total is above Rs 2,000 and the flag is not true |

The High-Value check is last, so the Customer is never asked twice about an Order that would fail
anyway. A changed ETA alone does not refuse the Order. The Order takes its items, total and ETA from the
Order Preview, because that is what the Customer agreed to. Saving the Order, marking the Confirmation
ID used and emptying the Cart are one commit.

`preview_order` adds `EMPTY_CART`, and `cancel_order` adds `TOO_LATE_TO_CANCEL`, whose message gives the
current Order Status. `RefusedError` therefore gains an optional message and an optional `order_id`.

## 3. The Simulator

```python
def order_status(
    placed_at: datetime, eta_minutes: int, cancelled_at: datetime | None, now: datetime, speed: int
) -> str: ...
```

| Order Status | Starts at | 35-minute ETA, speed 5 |
|---|---|---|
| `PLACED` | 0% of the ETA | 0 |
| `ACCEPTED` | 10% | 42 s |
| `PREPARING` | 30% | 2 min 6 s |
| `OUT_FOR_DELIVERY` | 60% | 4 min 12 s |
| `DELIVERED` | 100% | 7 min |

`cancelled_at` wins over the clock: a cancelled Order stays `CANCELLED`. The speed is a setting,
`SIMULATOR_SPEED`, 5 by default and at least 1.

## 4. Reading and cancelling

```python
async def get_order(session: AsyncSession, customer_id: uuid.UUID, order_id: str) -> OrderView: ...
async def cancel_order(session: AsyncSession, customer_id: uuid.UUID, order_id: str) -> OrderView: ...
```

`OrderView` holds the id, Order Status, Restaurant, items, address, total, ETA, and the placed and
cancelled times. Another Customer's Order gives the same "not found" as an id that does not exist.

## 5. Endpoints

The paths are proposed here; none is part of the fixed contract. All need a Bearer Token.

| Endpoint | Does |
|---|---|
| `POST /api/order-previews` | previews the Cart; no body |
| `POST /api/orders` | places the Order; the body has `confirmation_id` and `acknowledge_high_value` |
| `GET /api/orders` | every Order on the way, the newest first, or only the latest if none is; added for the Order Cards |
| `GET /api/orders/{order_id}` | one Order with its current Order Status |
| `GET /api/orders/{order_id}/events` | a stream of that Order after each change: see "Live tracking" in `docs/DECISIONS.md` |
| `POST /api/orders/{order_id}/cancel` | cancels it |

A refusal gives 409 with `reason_code` and `message`, plus `order_id` for `CONFIRMATION_USED`. An unknown
Order gives 404, and a badly shaped body gives 422.

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/services/orders.py` | preview, place, read and cancel |
| `apps/backend/app/services/simulator.py` | `order_status` and the shares in section 3 |
| `apps/backend/app/services/guardrails.py` | the new Reason Codes and messages, and the Rs 2,000 threshold |
| `apps/backend/app/core/settings.py` | `simulator_speed` |
| `apps/backend/app/api/routes/orders.py`, `app/api/schemas/orders.py` | the endpoints and shapes above, with no rules in them |

## Testing

pytest proves, against the throwaway Postgres: every Reason Code above, and that a refusal leaves the
Cart and the Confirmation ID as they were; Rs 2,000 passes and Rs 2,001 needs the flag; an Allergen added
after the preview stops the Order; a Confirmation ID used twice makes one Order, also when both calls run
at once; a Cart changed and changed back still works (ADR `0001`); one Customer can neither use another's
Confirmation ID nor see their Order; each Order Status at its exact starting moment.

No test waits. `order_status` takes the time as an argument, and other tests save rows whose `expires_at`
or `placed_at` is already in the past.

It does not prove that a person agreed to anything. Whether Genie asks before `place_order`, and again
above Rs 2,000, is for the Evals. The Trap Script attacks the same rules through `/mcp` once the Tools
exist.

## Open

- **What the hidden "budget traps" check.** Decision 2 takes them to mean the Rs 2,000 rule, the only one
  the brief states. If they expect an Order above the Profile's Budget to be stopped, decision 2 fails
  them. Worth asking the organisers; changing it needs no migration.
- ~~**Whether `track_order` works without an order id**, giving the latest Order.~~ Settled: it does. See
  decision 5 in `mcp-server.md`.

## Traps

- **Checking the Cart before `used_at` hides decision 3.** Placing an Order empties the Cart, so a retry
  would get `CART_CHANGED`, never see its `order_id`, and might order again. Checking expiry first does
  the same to a retry after 10 minutes.
- **Reading the Order Preview before taking the lock lets a race through.** Both calls see it unused. The
  unique `order_preview_id` still refuses the second Order, but as a database error and a 500, not as
  `CONFIRMATION_USED`. Lock first, then read.
- **Emptying the Cart takes two changes.** If only the Cart Items are deleted, `carts.restaurant_id`
  stays, and the next Dish from another Restaurant is refused with `DIFFERENT_RESTAURANT`.
- **An id that is not a uuid crashes the query.** A test may well send `"fake"`. The services take text and
  treat it as unknown, so the caller gets a refusal and not a 500.
- **Changing the speed moves Orders already on their way** (ADR `0003`). An Order may jump to `DELIVERED`
  when the setting changes.
- **Two cancels at once would overwrite `cancelled_at`.** Lock the Order row before reading it.
- **A race test can pass with no lock at all.** Opening a connection is slow, so the first call ended
  before the second began, and removing `FOR UPDATE` broke nothing. The test connects both calls first,
  then starts them together.
