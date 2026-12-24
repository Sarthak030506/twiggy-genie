# Commerce services: implementation plan

**Design Record:** [`docs/design/commerce-services.md`](../design/commerce-services.md). This file adds
no decisions.

Completing this plan lets a Customer search, open a menu and fill a Cart over REST, with the Allergen,
Diet, closed-Restaurant and city Guardrails enforced in the services. It covers the catalogue and Cart
half of M2 and the Cart part of M5. No migration and no new dependency is involved. Each step ends with
the check green and one local commit. Nothing is pushed.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design and plan are in git history before the code that follows them.

**Files**
- commit `CONTEXT.md`, `docs/design/commerce-services.md`, `docs/plans/commerce-services.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these three files and no secret.

**Blocked by:** none

### ✅ 2. Work out travel time

**Proves:** two pairs of coordinates give the travel minutes in design decision 2.

**Files**
- create `apps/backend/app/services/eta.py`
- test `apps/backend/tests/test_eta.py`

**Build:** one function for the straight-line distance in km (the haversine formula), and one that turns
it into whole minutes.

**Verify:** the check. Tests: the same point gives 0; Bengaluru's centre to R001 gives 21 minutes and to
R007 gives 11; a part of a minute is rounded up; both directions give the same answer.

**Blocked by:** step 1

### ✅ 3. Decide which Dishes are blocked

**Proves:** one function gives the right Reason Code for every Guardrail in this slice.

**Files**
- create `apps/backend/app/services/guardrails.py`
- test `apps/backend/tests/test_guardrails.py`

**Build:** `find_block()` and the Reason Codes from design section 2, in the order given there, and the
error that carries a Reason Code and a message when a service refuses. `find_block()` does not touch the
database.

**Verify:** the check. Tests: each of the four Diets against `veg`, `egg`, `nonveg` and `jain_friendly`
Dishes; each of the seven Allergens; no shared Allergen is not blocked; a closed Restaurant; another
city; a Dish blocked for all four reasons gives `ALLERGEN_BLOCKED`.

**Blocked by:** step 1

### ✅ 4. Add search

**Proves:** a Customer gets only Dishes they can have, from Restaurants where one Dish passes every
filter.

**Files**
- create `apps/backend/app/services/catalogue.py`
- modify `apps/backend/tests/conftest.py`: a fixture that seeds chosen Restaurants and all their Dishes
  from `data/`, through `scripts.seed`
- test `apps/backend/tests/test_catalogue_service.py`

**Build:** `SearchFilters`, the result shapes and `search_restaurants()` from design section 1, using
steps 2 and 3. See design decisions 1, 3, 8, 9, 10, 11, 13 and 14, and the wildcard trap.

**Verify:** the check. Tests:
- each filter alone, with its exact limit included, and capitals ignored in the three text filters;
- a Restaurant with one cheap nonveg Dish and one dear veg Dish does not match "veg under 300";
- the first Intent, on all of Bengaluru, gives 13 Dishes in 8 Restaurants before the limits of
  decision 10, and hides 8 for `ALLERGEN_BLOCKED` and 8 for `RESTAURANT_CLOSED`. "Spicy" here means
  `min_spice=3`;
- a soy-allergic Customer in Pune searching Chinese food at R011 gets no Restaurants, and 25 hidden;
- `dish_name="dosa"` does not return R007, and `restaurant_name="dosa junction 7"` does;
- `%` as a name matches nothing;
- no more than 10 Restaurants and 3 Dishes each come back, best rated first, and `total_restaurants`
  counts them all;
- a Restaurant in another city never appears;
- a Budget on the Profile changes nothing;
- the text of R007's Description is nowhere in the result.

**Blocked by:** steps 2 and 3

### ✅ 5. Add the menu

**Proves:** a menu shows every Dish, with a Reason Code on each one this Customer cannot have.

**Files**
- modify `apps/backend/app/services/catalogue.py`
- test `apps/backend/tests/test_catalogue_service.py`

**Build:** one function that returns a Restaurant and its Dishes, each with its ETA and Reason Code. An
unknown Restaurant raises an error of its own. See design decisions 3, 8 and 11.

**Verify:** the check. Tests: R001 returns 25 Dishes; a peanut Allergen marks its Lemon Rice and nothing
else for a `nonveg` Customer; every Dish of R013 is marked `RESTAURANT_CLOSED`; every Dish of R001 is
marked `OUTSIDE_CITY` for a Customer in Mumbai; R007 returns no Description; `R999` is refused.

**Blocked by:** step 4

### ✅ 6. Add the Cart

**Proves:** a Customer can set, change and remove Dishes in their own Cart, and a blocked Dish cannot
enter it.

**Files**
- create `apps/backend/app/services/cart.py`
- test `apps/backend/tests/test_cart_service.py`

**Build:** `set_cart_item()` and `view_cart()` from design section 3, for one Restaurant at a time. A Dish
from another Restaurant is refused with `DIFFERENT_RESTAURANT`; `replace_cart` comes in step 7. The Cart
row is created and locked as the traps describe, and the function commits before it returns. An unknown
Dish raises an error of its own. See design decisions 4, 6, 7 and 12.

**Verify:** the check. Tests:
- quantity 2 sent twice leaves 2, and 0 removes the Dish;
- 0 for a Dish that is not in the Cart changes nothing;
- after the last Dish is removed, a Dish from another Restaurant is accepted;
- each of the four Reason Codes is refused and leaves the Cart unchanged;
- adding an Allergen, closing the Restaurant and moving city each mark the Cart Items, and 0 still
  removes them;
- the total, and an ETA that uses the longest `prep_minutes`;
- an empty Cart has no Restaurant and no ETA;
- two Customers' Carts never mix.

**Blocked by:** steps 2 and 3

### ✅ 7. Replace a Cart from another Restaurant

**Proves:** a Cart is emptied only when the caller asks, and never holds two Restaurants.

**Files**
- modify `apps/backend/app/services/cart.py`
- test `apps/backend/tests/test_cart_service.py`

**Build:** the `replace_cart` argument. See design decision 5 and traps two to six.

**Verify:** the check. Tests: without the flag the Cart is unchanged; with it, only the new Dish is left;
a blocked Dish sent with the flag leaves the old Cart whole; the flag does nothing for the same
Restaurant; 0 with the flag, for a Dish from another Restaurant, changes nothing. One more test runs two
first calls at once, for Dishes from two Restaurants, on two real connections: one succeeds, the other
is refused. It commits for real, so it deletes its own rows at the end.

**Blocked by:** step 6

### ✅ 8. Add the search and menu endpoints

**Proves:** a caller can search and open a menu over HTTP with a Bearer Token.

**Files**
- ~~create `apps/backend/app/api/schemas/catalogue.py`~~ not needed: step 4 put the shapes in the service
  (24 Dec)
- create `apps/backend/app/api/routes/catalogue.py`
- modify `apps/backend/app/main.py`
- test `apps/backend/tests/test_catalogue_routes.py`

**Build:** the two `GET /api/restaurants` endpoints from design section 4. The filters are read as query
parameters, and the routes turn the services' errors into the status codes given there.

**Verify:** the check. Tests: search and a menu through HTTP; no token gives 401; an unknown Restaurant
gives 404; a misspelt filter, a negative price, a spice of 6 and a NUL character in a name give 422; no
response holds a Description. Then real requests to a running server on a throwaway Postgres.

**Blocked by:** step 5

### ✅ 9. Add the Cart endpoints

**Proves:** a caller can fill and read their Cart over HTTP, and a refusal carries its Reason Code.

**Files**
- create `apps/backend/app/api/schemas/cart.py`
- create `apps/backend/app/api/routes/cart.py`
- modify `apps/backend/app/main.py`
- test `apps/backend/tests/test_cart_routes.py`

**Build:** `GET /api/cart` and `PUT /api/cart/items/{dish_id}` from design section 4.

**Verify:** the check. Tests: add, change, remove and read through HTTP; 409 with the Reason Code for a
blocked Dish and for a second Restaurant; 404 for `D9999`; 422 for quantity -1 and 51 and for a misspelt
field; no token gives 401; one Customer's token never shows another's Cart. Then real requests to a
running server on a throwaway Postgres.

**Blocked by:** steps 7 and 8

### ✅ 10. Document search and the Cart in the README

**Proves:** a reader can search and fill a Cart by copying commands.

**Files**
- modify `README.md`: a new section after "Signing up and logging in"

**Build:** `curl` commands in the same form as the others, for a search, a menu, adding a Dish and
reading the Cart; the list of filters; what each Reason Code means.

**Verify:** run the commands exactly as written against a local server. ⚠ **a person must** run them
against the Neon dev database.

**Blocked by:** step 9

---

## A person must run

- [ ] Check that the Neon dev database is seeded: 120 Restaurants and 3,000 Dishes. If it is not, run
      `uv run --directory apps/backend python -m scripts.seed`: before the next item.
- [ ] The README's new commands against the Neon dev database: after step 10.

## Not in this plan

- **The Tools `search_restaurants`, `get_menu`, `add_to_cart` and `view_cart`:** the MCP slice, over these
  services.
- **`preview_order`, `place_order`, the Budget and the Simulator with its speed setting:** the Order
  slice. It calls `find_block()` again for every Cart Item.
- **The Trap Script:** the MCP slice, once there is a `/mcp` to attack.
- **The live Cart panel:** the web slice, over the endpoints from step 9.
