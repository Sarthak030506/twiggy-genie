# Eval Token: design record

`POST /api/eval/token`: creates a fresh Customer from a Diet, Allergens, a city and a Budget, and
returns a Bearer Token for them. It is part of the fixed contract, and the way into M3 and M5 for the
organisers' hidden tests and into M6 for our own Evals. It does not include `/mcp`, the Eval script or
any Guardrail, and it needs no migration. Grilled on 24 Dec 2026.

The path, the request fields and the response come from the contract in `docs/DECISIONS.md`. That an
Eval Token never expires is `auth-and-profile.md` decision 5.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | Unknown fields in the request are ignored. Signup refuses them. | The organisers write this request, not us. If they send one extra field, refusing it would fail every hidden test. The cost is that a misspelt `budget` goes unnoticed. |
| 2 | `diet`, `allergens` and `city` are required. `budget` is optional. | A missing or misspelt `allergens` must give a 422, not a Customer with "no allergies" whom the Allergen Guardrail cannot protect. 39 of the 40 Intents have no `budget`, so requiring it would break our own Evals. |
| 3 | Capitals and outer spaces in the city do not matter, and our own spelling is saved. A city outside our six gives a 422. | `bengaluru` should not fail a hidden test. Saving our spelling matters because Restaurants are stored under `Bengaluru`, so a different spelling on the Address would not match any of them. |
| 4 | The Address text is "City centre", with the coordinates already in `CITY_CENTRES`. | The contract gives only a city. A made-up street would look better in a demo, but it would be invented data and would not match the coordinates that the ETA uses. |
| 5 | The endpoint needs no login and no secret. | The contract has no field for one. The risk is small: a token only reaches the empty Customer made with it, so what is left to prevent is someone filling the database (decision 6). |
| 6 | Each IP address may make 200 calls an hour. Over that, the answer is 429 with a `Retry-After` header. | One limit for everyone would let a single caller lock out the organisers. 200 fits the 15 hidden tasks many times over, and 40 Intents on three models (120). A limit of 60 a minute sounds stricter but allows 86,400 new Customers a day from one IP; this allows 4,800. |
| 7 | The counts live in the app's memory, not in Postgres. | A table would mean a migration and an extra query on each call, to protect something of low value. The cost is that a restart clears the counts, and that they are only right with one server process. |
| 8 | Success returns 200, not the 201 that signup returns. | The brief names no code. A test that checks for exactly one is most likely to check for 200. |
| 9 | The Customer has no email and no password, and is never deleted. | Without them nobody can log in as this Customer; the token is the only way in. Deleting old ones would need a background job, or could break a token the organisers still use before 31 Jan. |
| 10 | Signup and the Profile update follow the same city rule as decision 3. | Otherwise `bengaluru` would be accepted here and refused at signup. The cost is a small change to code that already works. |

## 1. The contract

```python
class EvalTokenIn(BaseModel):          # no extra="forbid", unlike SignupIn (decision 1)
    diet: Diet
    allergens: list[Allergen]          # no default, so it must be sent (decision 2)
    city: str
    budget: Budget | None = None
```

`Diet`, `Allergen` and `Budget` are the types signup already uses, so both accept the same values. The
response is the existing `TokenOut`: `{"token": "..."}`.

| Case | Answer |
|---|---|
| Good request | 200 and the token |
| Missing field, unknown Diet or Allergen, unknown city | 422 |
| More than 200 calls in the hour from one IP | 429 |

## 2. Creating the Customer

```python
def find_city(city: str) -> str:
    """Our own spelling of the city, or UnknownCityError."""

async def create_eval_customer(
    session: AsyncSession, *, city: str, diet: str, allergens: list[str], budget: int | None
) -> str:
    """Saves the Customer, Address, Profile and Bearer Token together, and returns the token."""
```

All four rows are saved in one commit or not at all, as in signup. The two share the code that saves
the Address, Profile and Bearer Token, so a later change to one cannot miss the other. They differ in
the email and password, the Address text and the token's expiry, which is blank here.

`build_address()`, which signup and the Profile update already share, also calls `find_city()`, so all
three save the same spelling (decision 10).

## 3. The rate limit

```python
class RateLimit:
    """Counts calls per IP address. All counts start again when the hour ends."""

    def seconds_to_wait(self, ip: str, now: float) -> int | None:
        """None if the call is allowed. Otherwise, how long until the hour ends."""
```

One hour is shared by every IP, so the counts are cleared together and old IPs do not pile up in
memory. The cost is that a caller can make 200 calls just before the hour ends and 200 just after.

It is not a Guardrail. It protects the server, not an Order, and it applies to this endpoint only, so
it sits next to the auth dependency and not in `app/services/`.

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/api/routes/eval_token.py` | the endpoint, with no rules in it |
| `apps/backend/app/api/schemas/auth.py` | gains `EvalTokenIn` |
| `apps/backend/app/services/auth.py` | gains `create_eval_customer` and the saving code shared with signup; `build_address` calls `find_city` |
| `apps/backend/app/services/areas.py` | gains `find_city` |
| `apps/backend/app/core/rate_limit.py` | the counter, and the FastAPI dependency that gives 429 |
| `README.md` | how to get an Eval Token, which the brief asks for |

## Testing

pytest proves, against the throwaway Postgres: the exact request in the brief returns 200 and a token;
that token reads back the same Diet, Allergens, city and Budget from `GET /api/profile`; two identical
calls create two Customers; an extra field is ignored; a missing `allergens` and an unknown city are
refused and leave no rows; `bengaluru` is saved as `Bengaluru` here, at signup and in a Profile update;
the token has no expiry; every profile in `data/intents.json` is accepted. For the limit: call 201 is refused, another IP is not, and calls
are allowed again after the hour. The time is passed in, so no test waits.

It does not prove that the real caller's IP reaches the app through the host's proxy. A person checks
that after the first deploy. That the token works on `/mcp` is proved in the MCP slice.

## Open

- Which proxy addresses to trust, once the host is chosen: see Traps.

## Traps

- **Behind a proxy, every caller looks like one IP.** uvicorn reads `X-Forwarded-For` only from proxies
  it trusts, by default `127.0.0.1` and `::1` (checked on 0.58.0). On a host, the whole world would
  then share one limit of 200. `FORWARDED_ALLOW_IPS` must name the host's proxy.
- **Trusting every proxy lets a caller choose their own IP.** With `FORWARDED_ALLOW_IPS=*`, uvicorn
  takes the first address in the header. If the host's proxy adds to the header instead of replacing
  it, the caller wrote that first address, and a new one on each call avoids the limit.
- **A second server process doubles the limit.** Each process has its own memory, so
  `uvicorn --workers 2` allows up to 400 calls an hour.
- **The counts leak between tests.** The app is shared by the whole test run and every test client has
  the same IP. A test that uses up the limit makes later tests fail with 429 unless it is reset.
- **A plain `def` dependency would count calls in several threads at once.** FastAPI runs it in a thread
  pool, so two calls could both read 199 and both pass. `limit_eval_tokens` is `async` for this reason.
- **Our own Evals can hit the limit.** Five full runs of 40 Intents in an hour use it up on the live
  link. Locally, a restart clears it.
