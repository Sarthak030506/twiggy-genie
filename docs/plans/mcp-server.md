# MCP server: implementation plan

**Design Record:** [`docs/design/mcp-server.md`](../design/mcp-server.md). This file adds no decisions.

Completing this plan lets an MCP Client with a Bearer Token search, fill a Cart, place an Order, follow it
and cancel it at `/mcp`. It covers M3, except the check on the live link, which needs the deploy. No
migration is involved. There is one new dependency, `mcp`. Each step ends with the check green and one
local commit. Nothing is pushed.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design and plan are in git history before the code that follows them.

**Files**
- commit `docs/design/mcp-server.md`, `docs/plans/mcp-server.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these two files and no secret.

**Blocked by:** none

### ✅ 2. Find the Orders to track

**Proves:** a Customer's Orders that are on the way can be found without an id.

**Files**
- modify `apps/backend/app/services/orders.py`
- test `apps/backend/tests/test_orders_service.py`

**Build:** `track_orders()` from design section 3, on top of `find_order()`, `current_status()` and
`build_order_view()`. See design decision 5.

**Verify:** the check. Tests, which move `placed_at` into the past to reach each Order Status:
- with an id, that one Order, also when it is delivered or cancelled;
- `"fake"`, an unknown uuid and another Customer's Order give the same error;
- without an id, two Orders on the way both come back, newest first, and a delivered and a cancelled one
  do not;
- each of the four Order Statuses that count as on the way does count;
- with none on the way, only the latest Order, once when it is delivered and once when it is cancelled;
- a Customer who never ordered gets an empty list, also when another Customer has Orders.

**Blocked by:** step 1

### ✅ 3. Serve `/mcp` with a Bearer Token and the first Tool

**Proves:** an MCP request with a valid Bearer Token reaches a Tool as the right Customer, and one without
never does.

**Files**
- modify `apps/backend/pyproject.toml`, `apps/backend/uv.lock`: `mcp>=2.4.1,<3`
- create `apps/backend/app/mcp/server.py`: the server, `BearerTokenVerifier` and `open_session()`
- create `apps/backend/app/mcp/tools.py`: `view_cart`
- modify `apps/backend/app/core/settings.py`, `.env.example`: `MCP_ALLOWED_HOSTS`, a JSON list
- modify `apps/backend/app/main.py`
- modify `apps/backend/tests/conftest.py`: the app started once for the whole run, and an MCP client on the
  test's own session
- test `apps/backend/tests/test_mcp_server.py`

**Build:** the server from design sections 4 and 5, added as one route and started by the app's
lifespan. The default hosts are `localhost` and `127.0.0.1`, each with and without a port. See design
decisions 8, 9 and 10, and every trap except the ones on spice limits and `quantity`.

**Verify:** the check. Tests, each sending a real MCP request to `/mcp`:
- `view_cart` returns the caller's own Cart, as structured fields and as text;
- two Customers who call at the same time, on two real connections, each get their own Cart. This test
  commits for real, so it deletes its own rows at the end;
- no header, an unknown token and an expired token each give 401, and no Tool runs;
- after logout, the same token gives 401;
- an Eval Token works;
- a call that was not preceded by `initialize` works;
- `localhost` and `localhost:8000` are accepted, and a hostname that is not listed gives 421;
- an unknown `/api` path still gives FastAPI's JSON 404, and a wrong method on a REST route still gives
  405.

**Blocked by:** step 1

### ✅ 4. Add the menu and Cart Tools, with refusals

**Proves:** a Guardrail that refuses a call over MCP is visible as an error with its Reason Code.

**Files**
- create `apps/backend/app/mcp/refusals.py`
- modify `apps/backend/app/mcp/tools.py`: `get_menu`, `add_to_cart`
- test `apps/backend/tests/test_mcp_tools.py`

**Build:** the decorator from design section 2 and the two Tools, with the limits that the REST routes use
for the same values. See design decisions 1, 2 and 4, and the trap on `quantity`.

**Verify:** the check. Tests:
- the menu of `R001` has 25 Dishes, and blocked ones carry their Reason Code;
- `add_to_cart` with only `dish_id` leaves one; `quantity` 2 sent twice leaves 2; 0 removes the Dish;
- `ALLERGEN_BLOCKED`, `DIET_BLOCKED`, `RESTAURANT_CLOSED`, `OUTSIDE_CITY` and `DIFFERENT_RESTAURANT` each
  give the shape in design section 2, with the same fields in the text, and the Cart is unchanged;
- `replace_cart` replaces the Cart;
- `R999` gives `UNKNOWN_RESTAURANT` and `D9999` gives `UNKNOWN_DISH`;
- an extra `restaurant_id` is ignored;
- `quantity` as `false`, -1 or 51, `replace_cart` as `"yes"`, and an id with a NUL character are errors
  without a Reason Code, and the Cart is unchanged.

**Blocked by:** step 3

### ✅ 5. Add the search Tool

**Proves:** a caller can search over MCP, and a filter that we do not have is never dropped in silence.

**Files**
- modify `apps/backend/app/mcp/tools.py`: `search_restaurants`
- test `apps/backend/tests/test_mcp_tools.py`

**Build:** one argument for each field of `SearchFilters`, with the same types. The published input schema
also says that no other argument is allowed. See design decision 3 and the trap on spice limits.

**Verify:** the check. Tests:
- the Tool's arguments are exactly the fields of `SearchFilters`;
- the first Intent (veg, no peanut, spicy, under Rs 300, in 30 minutes) gives the same result as the REST
  route;
- no arguments at all works;
- a soy Allergen and Chinese food give a `hidden` count;
- `max_prise` is an error that names it;
- `min_spice` above `max_spice` is an error with the message from `SearchFilters`;
- with a Restaurant whose Description holds an injection (`R023`), neither search nor its menu contains
  the Description.

**Blocked by:** step 4

### ✅ 6. Add the Order Tools

**Proves:** a whole Order can be placed over MCP, and never without a valid Confirmation ID.

**Files**
- modify `apps/backend/app/mcp/tools.py`: `preview_order`, `place_order`, `track_order`, `cancel_order`,
  and the marks from design decision 11 on all eight
- test `apps/backend/tests/test_mcp_orders.py`

**Build:** the four Tools from design section 1, and `TrackResult` from section 3. `acknowledge_high_value`
is as strict as in `schemas/orders.py`. See design decisions 5, 6, 7 and 11.

**Verify:** the check. Tests:
- from `POST /api/eval/token` to search, Cart, preview, place, track and cancel, all through HTTP;
- `place_order` with `"fake"` gives `CONFIRMATION_INVALID`, an expired one `CONFIRMATION_EXPIRED`, and a
  second use `CONFIRMATION_USED` with `order_id`; none makes a new Order;
- above Rs 2,000, `HIGH_VALUE_NOT_ACKNOWLEDGED` without the flag, and with it as `"yes"` an error; then the
  same Confirmation ID works with `true`;
- an `address` sent to `place_order` changes nothing: the Order has the Profile's Address;
- an empty Cart gives `EMPTY_CART`, and a late cancel `TOO_LATE_TO_CANCEL`;
- `track_order` gives a list with an id, without one, and for a Customer who never ordered;
- `cancel_order` without an id is an error;
- one Customer's token never places from, tracks or cancels another's;
- exactly the eight names are listed, each with a description, an input schema and an output schema; none
  has an argument whose name holds `user`, `customer` or `address`; the marks are those of decision 11.

Then a script with the SDK's own client, against a running server on a throwaway Postgres: list the Tools
and place one Order. The client also checks each result against its published output schema.

**Blocked by:** steps 2 and 5

### ✅ 7. Document `/mcp` in the README

**Proves:** a reader can connect an MCP Client by following the README.

**Files**
- modify `README.md`: a new section after "Placing and following an Order", and the sentence in "Signing up
  and logging in" that says `/mcp` does not exist yet

**Build:** how to get a token and connect MCP Inspector and Cursor; the eight Tools with their arguments;
the refusal fields and the three `UNKNOWN_*` Reason Codes; how to set `MCP_ALLOWED_HOSTS`.

**Verify:** follow it exactly as written with MCP Inspector's command-line mode against a local server. ⚠
**a person must** connect with MCP Inspector in the browser and with Cursor, against the Neon dev database.

**Blocked by:** step 6

---

## A person must run

- [ ] The Neon dev database must be migrated and seeded: before the next item.
- [ ] MCP Inspector in the browser: connect with a Bearer Token, list the eight Tools, place one Order and
      cancel it. After step 7.
- [ ] Cursor: connect with a Bearer Token and order something in plain words. Check that it asks before
      `place_order`. After step 7.

## Not in this plan

- **The Trap Script:** its own slice, next, now that there is a `/mcp` to attack.
- **The Dockerfile, the deploy and the live `/mcp`:** the deploy slice. It sets `MCP_ALLOWED_HOSTS` to the
  live hostname.
- **Genie:** its own slice, as a client of these Tools.
- **Where a React build is served from:** the web slice.
- **`GET /api/orders`, a list over REST:** the web slice, if a screen needs it.
- **The status table, the AI usage log and the open question in `docs/design/orders.md`:** `/land`.
