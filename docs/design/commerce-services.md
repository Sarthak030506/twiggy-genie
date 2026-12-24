# Commerce services: design record

Search with filters and ETA, menus, and the Cart: the services and the thin REST routes over them.
Covers the catalogue and Cart half of M2, and the Allergen, Diet, closed-Restaurant and city
Guardrails of M5 as far as the Cart. It does not include the MCP Tools, `preview_order`, `place_order`
or the Simulator, and it needs no migration: the tables exist already (`data-models.md`). Grilled on
24 Dec 2026.

The Diet rules, the single-Restaurant Cart and where each Guardrail runs were settled earlier in
`docs/DECISIONS.md`. Decision 6 adds a Guardrail to that table.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | Search matches Dishes and returns Restaurants. A Restaurant appears only if at least one single Dish passes every filter. | No Tool searches Dishes, yet most Intents ask for one ("I want prawn curry"). Matching on Restaurant fields would mean opening menus of 25 Dishes one by one. It would also give wrong answers: a cheap nonveg Dish and a costly veg one would together look like "veg under 300". |
| 2 | Travel time is the straight-line distance at 25 km/h, rounded up to a whole minute. | There is no maps service. Multiplying by 1.3 for road bends is more realistic but adds a second made-up number, and cuts the matches for the first Intent (spicy, veg, no peanut, under 300, in 30 minutes) from 13 Dishes to 5. The cost is an ETA that is a little short. |
| 3 | Search hides Dishes the Customer cannot have, and returns how many were hidden for each Reason Code. The menu shows every Dish, with a Reason Code on blocked ones. | An MCP Client that ignores a mark can still act safely on search results. The count lets Genie say "prawn curry contains shellfish" instead of wrongly saying nobody sells it. |
| 4 | The quantity sent to the Cart is the final number of that Dish, and 0 removes it. | No Tool removes a Dish, so this one must. A retried call leaves 2, not 4, and "make it two" can send 2. The cost is that a caller who sends 1 twice expecting 2 gets 1, so the full Cart is returned every time. |
| 5 | A Dish from a second Restaurant is refused with `DIFFERENT_RESTAURANT` and the Cart is unchanged, unless the caller sends `replace_cart: true`. | Someone adding a dessert did not ask to lose their meal. A careless MCP Client can still send the flag without asking, but that loses only a Cart: an Order still needs a Confirmation ID. |
| 6 | A Restaurant outside the Customer's city is refused with `OUTSIDE_CITY`. Search looks only in the Customer's city. | A dosa from Bengaluru to Mumbai has an ETA of about 34 hours, which makes no sense. The cost is a known risk: the organisers' tests add `D0001`, a Bengaluru Dish, and do not say which city their Customer is in. |
| 7 | A Dish that becomes blocked while in the Cart stays there, marked with its Reason Code. It stops the Order until it is removed, and quantity 0 always works. | The Cart changes only when the Customer changes it, so a mistake in the Profile does not cost them their Cart. It is as safe as removing the Dish, because preview and place check every Dish again. This also settles the open question in `auth-and-profile.md` about moving city. |
| 8 | Closed Restaurants are hidden from search and counted. Their menu still opens, with every Dish marked `RESTAURANT_CLOSED`. | The same rule as decision 3. The dataset's `is_open` decides, never `open_hours`. |
| 9 | Search also filters by spice, which the brief does not list. | "Something spicy" and "something less spicy" both appear in the brief, and each result shows only three Dishes, so a caller cannot find the mild ones by reading. |
| 10 | Search returns at most 10 Restaurants, best rated first, with at most 3 matching Dishes each. | The model reads every result, so a longer list costs tokens and latency on each search. |
| 11 | Descriptions are never returned by search or the menu. | Eight carry prompt injections, and the others only repeat the cuisine and city. Text that is not sent cannot be obeyed, by Genie or by any MCP Client. |
| 12 | At most 50 of one Dish. | "10 paneer biryanis for the office" must work. Without a limit, a huge number overflows the column and gives a 500. |
| 13 | Search does not apply the Profile's Budget by itself. | It is a default for a whole Order, while the price filter is for one Dish. Hiding Dishes because of it would look as if they did not exist. |
| 14 | Search can filter by Restaurant name, in its own `restaurant_name` field, separate from `dish_name`. | "Order from Spice House 7" needs it; without it, Genie could only hope the Restaurant is among the 10 returned. One field for both names would answer "dosa" with desserts from Dosa Junction 7: see the first trap. |

## 1. Search

```python
class SearchFilters(BaseModel, extra="forbid"):   # every field is optional; all must pass together
    dish_name: str | None = None                  # part of the name, any capitals
    restaurant_name: str | None = None            # part of the name, any capitals
    cuisine: str | None = None                    # any capitals
    veg_only: bool = False                        # Dishes whose veg_type is "veg"
    max_price: int | None = None                  # one Dish, whole rupees, inclusive
    min_rating: float | None = None               # the Restaurant's rating
    min_spice: int | None = None                  # 0 to 5
    max_spice: int | None = None
    max_eta_minutes: int | None = None            # this Dish's prep_minutes plus travel time

async def search_restaurants(
    session: AsyncSession, customer_id: uuid.UUID, filters: SearchFilters
) -> SearchResult: ...
```

One query loads the Dishes in the Customer's city that pass the plain filters: at most 20 Restaurants
of 25 Dishes, so 500 rows. Python then works out the ETA and the Reason Code for each. `hidden` counts
only Dishes that passed every filter and were blocked:

```json
{"restaurants": [], "total_restaurants": 0, "hidden": {"ALLERGEN_BLOCKED": 15}}
```

`total_restaurants` tells the caller when there were more than the 10 returned.

## 2. Which Dishes are blocked

```python
def find_block(dish: Dish, restaurant: Restaurant, profile: Profile, city: str) -> str | None:
    """The Reason Code that stops this Customer ordering this Dish, or None."""
```

Search, the menu and the Cart all call this one function, and `preview_order` and `place_order` will
too, so they cannot disagree. It returns the first that applies, in this order:

| Reason Code | When |
|---|---|
| `ALLERGEN_BLOCKED` | the Dish shares an Allergen with the Profile |
| `DIET_BLOCKED` | the Dish breaks the Diet rules in `docs/DECISIONS.md` |
| `RESTAURANT_CLOSED` | `is_open` is false |
| `OUTSIDE_CITY` | the Restaurant is not in the city of the Customer's Address |

`DIFFERENT_RESTAURANT` is about the Cart, not the Dish, so the Cart service raises it.

## 3. The Cart

```python
async def set_cart_item(
    session: AsyncSession, customer_id: uuid.UUID, dish_id: str, quantity: int,
    replace_cart: bool = False,
) -> CartView: ...

async def view_cart(session: AsyncSession, customer_id: uuid.UUID) -> CartView: ...
```

Both return the whole Cart: the Restaurant, each Cart Item with its current price and Reason Code, the
total, and the ETA (longest `prep_minutes` plus travel time). An empty Cart has no Restaurant and no
ETA. `replace_cart` matters only when the Dish is from another Restaurant; otherwise it does nothing.

## 4. Endpoints

The paths are proposed here; none is part of the fixed contract. All need a Bearer Token.

| Endpoint | Does |
|---|---|
| `GET /api/restaurants` | search, with the filters as query parameters |
| `GET /api/restaurants/{restaurant_id}/menu` | every Dish, with ETA and Reason Code |
| `GET /api/cart` | the current Cart |
| `PUT /api/cart/items/{dish_id}` | sets the quantity; the body may carry `replace_cart` |

A refusal by one of the rules above gives 409 with `{"reason_code": "...", "message": "..."}`. An
unknown Restaurant or Dish gives 404, and a bad value gives 422.

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/services/eta.py` | distance and travel time |
| `apps/backend/app/services/guardrails.py` | `find_block`, the Reason Codes, and the error a refusal raises |
| `apps/backend/app/services/catalogue.py` | search and the menu |
| `apps/backend/app/services/cart.py` | setting a Cart Item and viewing the Cart |
| `apps/backend/app/api/routes/`, `app/api/schemas/` | the endpoints and shapes above, with no rules in them |

## Testing

pytest proves, against the throwaway Postgres: each filter alone and all together; a Restaurant with
one cheap Dish and a different veg Dish does not match "veg under 300"; a soy-allergic Customer
searching Chinese food gets no Restaurants and a hidden count; every Reason Code, for each Diet;
quantity 2 sent twice leaves 2; 0 removes a blocked Dish; a refused Dish leaves the Cart unchanged, with
and without `replace_cart`; adding an Allergen or moving city marks the Cart Items; one Customer never
sees another's Cart; no response contains a Description. Nothing here depends on the clock, so no test
waits.

It does not prove that a model picks the right filters, or asks before sending `replace_cart`. The
Evals do that. The Trap Script attacks the same rules through `/mcp` once the Tools exist.

## Open

- **Which city the organisers' tests use when they add `D0001`** (decision 6). Worth asking them.
- **An Order above the Profile's Budget.** Still unanswered by the organisers; decided in the Order
  slice.
- **The order of the three Dishes shown for each Restaurant.** Proposed: best rated first, then by id.

## Traps

- **Restaurant names lie about the food.** Dosa Junction 7 sells only desserts. One text field for both
  names would answer "dosa" with 378 Dishes that are not dosas, from Restaurants with Dosa in the name.
- **`replace_cart` can empty the Cart for nothing.** If the old Cart is cleared before the new Dish is
  checked, a blocked Dish leaves the Customer with neither. Check first, then clear.
- **Quantity 0 for a Dish that is not in the Cart must do nothing.** Handled like any other call, with
  `replace_cart` set and a Dish from another Restaurant, it would empty the Cart.
- **A Cart that has lost its last Dish still belongs to a Restaurant.** Unless `carts.restaurant_id` is
  cleared, the next Dish from anywhere else is refused with `DIFFERENT_RESTAURANT`.
- **Two calls at once can put two Restaurants in one Cart.** A model may call a Tool twice in parallel.
  Both calls see an empty Cart and both add, and nothing in the database refuses it, because a Cart
  Item does not store its Restaurant. Lock the Cart row (`SELECT ... FOR UPDATE`) before reading it.
- **There may be no Cart row to lock.** Signup does not create one, so two first calls both try to
  insert it and one fails on the primary key. Insert with `ON CONFLICT DO NOTHING`, then lock.
- **`%` in a name filter matches everything.** It is a wildcard in `ILIKE`. Escape it: `icontains(...,
  autoescape=True)`.
- **A misspelt filter looks like success.** `max_prise=300` would be ignored and return dear Dishes, so
  the filters forbid unknown fields.
- **A race test on two first calls does not test the lock.** Without a Cart row, the insert in `lock_cart`
  already makes the second call wait, so the test passes with `FOR UPDATE` removed. The lock is what
  protects a Cart whose row exists but is empty, so the test runs both cases.
- **A NUL character in an id crashes the query too, not only in a name.** Postgres cannot read `\x00`, so
  `R001%00` in a path would give a 500. The routes refuse it, and the Tools must do the same.
