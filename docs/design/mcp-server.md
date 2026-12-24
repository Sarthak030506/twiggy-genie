# MCP server: design record

The eight Tools at `/mcp`, over Streamable HTTP, with a Bearer Token per Customer. Covers M3, and lets
the Guardrails of M5 be reached the way the hidden tests reach them. Every Tool is a thin wrapper over a
service that already exists. It does not include Genie, the Trap Script or the deploy, and it needs no
migration. Grilled on 24 Dec 2026.

The Tool names and the path come from the contract in `docs/DECISIONS.md`. What each service checks was
settled in `commerce-services.md` and `orders.md`, and is not repeated here. The behaviour of the MCP
SDK described below was checked on version 2.4.1.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | A refusal is an MCP error result (`isError: true`) with `reason_code` and `message` as structured fields, and the same as text. | The SDK's own error is one sentence, so a caller would have to pick the Reason Code out of it. A normal result with `refused: true` inside would look like success to a test that checks only `isError`. The cost is one small helper~~, and that the published output schema describes only successful results, so the README lists the refusal fields~~. **Changed during the build:** each published output schema allows either the successful result or a refusal, because some MCP Clients hide a refusal that does not fit it. See the last trap. |
| 2 | An unknown id is refused in the same way, with `UNKNOWN_RESTAURANT`, `UNKNOWN_DISH` or `UNKNOWN_ORDER`. | A Tool has no 404. Without a code, a caller could not tell a wrong id from a crash. |
| 3 | `search_restaurants` refuses an argument it does not know. The other seven Tools ignore one. | The SDK drops unknown arguments silently. In search, a dropped `max_prise` returns dear Dishes that look like matches. Elsewhere, dropping is safe: an `address` changes nothing, and a misspelt `acknowledge_high_value` means the Order is refused. Refusing everywhere could fail a harmless call, such as `add_to_cart` with an extra `restaurant_id`, because the brief fixes the Tool names but not their arguments. The cost is that a test which guesses a search argument we lack gets an error. |
| 4 | `quantity` in `add_to_cart` is 1 if it is not sent. | "Add D0001" plainly means one. It is still the final number and not how many to add (`commerce-services.md` decision 4), and the whole Cart comes back, so a wrong guess is visible. |
| 5 | `track_order` works without an `order_id`: it returns every Order that is on the way, or the latest one if none is. | A Customer who asks "where's my food?" in a new chat has no id to give, and no Tool lists Orders. Picking the latest would be a guess when two are on the way, so the caller gets both and asks. The latest finished Order is returned because Orders move at 5 times real speed: "it was delivered" is a better answer than "you have no Orders". |
| 6 | `track_order` always returns a list, `orders`, even for one Order. | A Tool has one output schema. The cost is that a caller looking for `status` at the top of the result will not find it there. |
| 7 | `cancel_order` requires an `order_id`. | Reading the wrong Order does no harm, but a cancelled Order cannot be brought back. `track_order` supplies the id. |
| 8 | The server keeps no MCP sessions. Each call stands alone. | The link runs unattended until 31 Jan. With sessions, a restart or a new deploy would break every connected MCP Client. Nothing is lost, because the Cart is already in Postgres. |
| 9 | `/mcp` uses the Bearer Token lookup that REST uses. A missing, unknown or expired token gets a 401 before any Tool runs. | One lookup cannot disagree with itself. A Tool that ran without a Customer would need its own check, eight times over. |
| 10 | The hostnames that `/mcp` answers to are a setting. | The SDK accepts only `localhost` by default and answers 421 to any other name, so it would pass every local check and fail on the live link. |
| 11 | `search_restaurants`, `get_menu`, `view_cart` and `track_order` are marked read-only, and `cancel_order` destructive. The other three carry no mark. | An MCP Client may use these marks to decide when to ask a person. The MCP standard treats an unmarked Tool as possibly destructive, so `place_order`, which spends money, keeps the careful default. The marks are only hints and protect nothing by themselves. |

## 1. The Tools

| Tool | Arguments | Returns |
|---|---|---|
| `search_restaurants` | the nine filters of `SearchFilters`, each optional | `SearchResult` |
| `get_menu` | `restaurant_id` | `RestaurantView` |
| `add_to_cart` | `dish_id`, `quantity = 1`, `replace_cart = false` | `CartView` |
| `view_cart` | none | `CartView` |
| `preview_order` | none | `OrderPreviewView` |
| `place_order` | `confirmation_id`, `acknowledge_high_value = false` | `OrderView` |
| `track_order` | `order_id`, optional | `TrackResult` |
| `cancel_order` | `order_id` | `OrderView` |

No Tool takes a Customer, a user id or an address. The return types are the services' own views, so a
Tool and its REST route cannot describe the same thing differently. Arguments have the limits that REST
has: ids refuse a NUL character, and `quantity` and the two flags accept only a real number or a real
`true`.

Each Tool's description is written for a model that has never seen this project. It says what the names
do not: that `quantity` is the final number and 0 removes the Dish; that the Customer must see the Order
Preview and say yes before `place_order`; that above Rs 2,000 they must agree a second time; that if
`track_order` returns more than one Order, the Customer is asked which one they mean. These are advice.
What protects the Customer is in the services.

## 2. Refusals

```json
{"isError": true,
 "structuredContent": {"reason_code": "ALLERGEN_BLOCKED",
                       "message": "This Dish contains an Allergen on your Profile."}}
```

`CONFIRMATION_USED` also carries `order_id`, as in REST. One decorator on every Tool turns
`RefusedError` and the three "unknown" errors of the services into this shape, so no Tool holds a rule.

An argument of the wrong type or outside its limits is also `isError: true`, but with the SDK's text
only and no Reason Code: it is a mistake in the call and not a refusal. A crash gives only "Error
executing tool" and the Tool's name, and the details stay in the server's log.

## 3. Tracking Orders

```python
class TrackResult(BaseModel):
    orders: list[OrderView]        # newest first

async def track_orders(
    session: AsyncSession, customer_id: uuid.UUID, order_id: str | None = None
) -> list[OrderView]: ...
```

| Call | Returns |
|---|---|
| with an `order_id` | that Order, or `UNKNOWN_ORDER` |
| without, one or more on the way | all of those |
| without, none on the way | the latest Order, `DELIVERED` or `CANCELLED` |
| without, never ordered | an empty list |

On the way means `PLACED`, `ACCEPTED`, `PREPARING` or `OUT_FOR_DELIVERY`. Order Status is not stored
(ADR `0003`), so the service loads the Customer's Orders and works out each one in Python.

## 4. Who is calling

```python
class BearerTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        """The Customer's id goes in `subject`. None gives a 401."""
```

It calls `find_customer_id`. A Tool reads the Customer from the token that the SDK checked for this
request, never from an argument. In a prototype, 20 calls at once with 20 tokens each saw their own
Customer.

We are not an OAuth server: tokens come from signup, login or `POST /api/eval/token`. The SDK still
demands an `issuer_url` before it accepts a verifier. Leaving `resource_server_url` empty keeps it from
advertising a login that does not exist.

## 5. One app

The MCP server runs inside the FastAPI app, in the same process. The SDK's app is added as one route at
exactly `/mcp`, so every other path stays FastAPI's. Replies are plain JSON and not an event stream,
because no Tool reports progress.

A Tool is not a FastAPI route, so it cannot use `Depends(get_session)`. Each call opens its own database
session through one function, `open_session()`, and closes it at the end.

`MCP_ALLOWED_HOSTS` lists the accepted hostnames. By default it holds `localhost` and `127.0.0.1` on any
port, which is also how Genie will reach `/mcp` from inside the same server.

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/mcp/server.py` | the MCP server, the token verifier and `open_session` |
| `apps/backend/app/mcp/tools.py` | the eight Tools and their descriptions |
| `apps/backend/app/mcp/refusals.py` | the decorator that turns a service's error into a refusal |
| `apps/backend/app/services/orders.py` | gains `track_orders` |
| `apps/backend/app/main.py` | adds the `/mcp` route and starts the MCP server with the app |
| `apps/backend/app/core/settings.py`, `.env.example` | `MCP_ALLOWED_HOSTS` |
| `apps/backend/pyproject.toml` | the `mcp` package, below version 3 |
| `README.md` | connecting an MCP Client, the Tools and the refusal fields |

## Testing

pytest proves, by sending real MCP requests to `/mcp` in the app: exactly the eight names are listed,
each with an input and an output schema; no Tool has an argument for a user or an address; the arguments
of `search_restaurants` are the fields of `SearchFilters`; a missing, unknown or expired token gets a
401; one Customer can neither see nor cancel another's Order; a refusal from each of the services has the
shape in section 2; search refuses an unknown argument and `add_to_cart` ignores one; every row of the
table in section 3; a whole Order from an Eval Token to `place_order`; no result contains a Description;
a hostname that is not in the setting gets a 421. Every rule inside the services is already tested
there and is not tested again.

It does not prove that a real MCP Client can connect. A person checks that with MCP Inspector and Cursor,
first locally and then on the live link. Whether a model follows the descriptions is for the Evals, and
the Trap Script attacks the Guardrails.

## Open

- **The live hostname**, once the host is chosen.

## Traps

- **The live link answers 421 to everything.** This is what a forgotten `MCP_ALLOWED_HOSTS` looks like.
  `/health` and REST keep working, because only `/mcp` checks the name.
- **`localhost:*` does not match `localhost`.** In the SDK's list, `:*` needs a port to be there. A name
  that is also called without one, such as the live hostname, must be listed as it is.
- **`/mcp` fails while every other route works.** The startup of an app inside another app never runs, so
  FastAPI's startup must start the MCP server. In tests nothing runs it at all: httpx does not start the app.
- **The MCP server can be started only once in a process.** A second start raises `RuntimeError`, so a
  test fixture that starts the app for each test fails on the second one. It must last the whole run.
- **`dependency_overrides` does not reach a Tool.** Tests that replace `get_session` would leave the
  Tools and the token lookup on the real `DATABASE_URL`. Tests must replace `open_session` as well.
- **Swapped spice limits look like a crash.** `SearchFilters` refuses `min_spice` above `max_spice`, but
  the Tool builds it after the SDK has checked the arguments. The error then counts as unexpected and the
  caller sees no reason. The Tool must turn it into a `ToolError` with the message.
- **`quantity: false` removes the Dish.** Without a strict type, `false` is read as 0.
- **Mounting the SDK's app, the usual way to add one, breaks something either way.** At `/mcp` the path
  becomes `/mcp/mcp`, because the app already has it inside. At `/` it catches everything that is left:
  REST's 404 turns into plain text, a wrong method gives 404 and not 405, and a React build served from
  `/` would compete with it. A single route at `/mcp` does none of this.
- **A refusal fails the published output schema, and some MCP Clients then hide it.** The TypeScript SDK
  1.x (checked on 1.32.3) compares `structuredContent` with the output schema even when `isError` is true.
  It throws "Structured content does not match the tool's output schema", and the Reason Code is lost.
  The Python SDK and MCP Inspector 2.20 skip the comparison for errors, so tests with them do not show it.
  So `allow_refusal` makes every output schema allow either shape, which works with all three.
