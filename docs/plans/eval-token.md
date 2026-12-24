# Eval Token: implementation plan

**Design Record:** [`docs/design/eval-token.md`](../design/eval-token.md). This file adds no decisions.

Completing this plan makes `POST /api/eval/token` create a fresh Customer and return a Bearer Token for
them, up to 200 times an hour for each IP address. It is part of the fixed contract and is needed by M3,
M5 and M6. No migration and no new dependency is involved. Each step ends with the check green and one
local commit. Nothing is pushed.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design and plan are in git history before the code that follows them.

**Files**
- commit `docs/design/eval-token.md`, `docs/plans/eval-token.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these two files and no secret.

**Blocked by:** none

### ✅ 2. Find a city whatever its capitals

**Proves:** signup and the Profile update save `bengaluru` as `Bengaluru`, and still refuse a city
outside our six.

**Files**
- modify `apps/backend/app/services/areas.py`
- modify `apps/backend/app/services/auth.py`
- test `apps/backend/tests/test_areas.py`
- test `apps/backend/tests/test_auth_service.py`
- test `apps/backend/tests/test_profile_service.py`

**Build:** `find_city()` from design section 2. It ignores capitals and outer spaces, returns our own
spelling, and raises the existing `UnknownCityError` for anything else. `build_address()` calls it, which
covers signup and the Profile update. See design decision 10.

**Verify:** the check. Tests: each of the six cities is found in lower case, in capitals and with outer
spaces; `Atlantis`, an empty string and only spaces are refused; signup and a Profile update with
`bengaluru` save `Bengaluru` and keep a preset Area's own coordinates.

**Blocked by:** step 1

### ✅ 3. Create an Eval Token Customer

**Proves:** one call saves a fresh Customer, Address, Profile and Bearer Token together, or nothing.

**Files**
- modify `apps/backend/app/services/auth.py`
- test `apps/backend/tests/test_auth_service.py`

**Build:** move the part of `sign_up()` that saves the Address, Profile and Bearer Token into a function
that `create_eval_customer()` also calls. `add_bearer_token()` takes the expiry from its caller, blank
for an Eval Token. See design decisions 3, 4 and 9.

**Verify:** the check, with every existing signup test passing unchanged. New tests: the four rows are
saved with a blank email, password and expiry, the text "City centre" and the city's coordinates;
`bengaluru` is saved as `Bengaluru`; two identical calls create two Customers; a blank Budget is
accepted; an unknown city leaves no rows.

**Blocked by:** step 2

### ✅ 4. Count calls per IP address

**Proves:** call 201 in an hour is refused, and only for the IP that made the other 200.

**Files**
- create `apps/backend/app/core/rate_limit.py`
- test `apps/backend/tests/test_rate_limit.py`

**Build:** the `RateLimit` class from design section 3, and a FastAPI dependency that reads
`request.client.host` and raises 429 with a `Retry-After` header. The class takes the time as an
argument; the dependency passes in `time.monotonic()`.

**Verify:** the check. Tests, on the class with made-up times: 200 calls are allowed and call 201 gives
the seconds left in the hour; another IP is still allowed; the first IP is allowed again once the hour
ends; old IPs are gone from memory after that.

**Blocked by:** step 1

### ✅ 5. Add the endpoint

**Proves:** the exact request in the brief returns 200 and a token that identifies the new Customer.

**Files**
- modify `apps/backend/app/api/schemas/auth.py`
- create `apps/backend/app/api/routes/eval_token.py`
- modify `apps/backend/app/main.py`
- modify `apps/backend/tests/conftest.py`: the `client` fixture starts each test with no calls counted
- test `apps/backend/tests/test_eval_token_routes.py`

**Build:** `EvalTokenIn` from design section 1, and a route that calls `create_eval_customer()` behind
the dependency from step 4. An unknown city becomes a 422, as in signup.

**Verify:** the check. Tests: the brief's request returns 200 with only `token` in the body, and
`GET /api/profile` with that token returns the same values; every profile in `data/intents.json` is
accepted; an extra field is ignored; a missing `diet`, `allergens` or `city`, an unknown Allergen and an
unknown city each give 422; call 201 gives 429 with `Retry-After`. Then real requests to a running
server on a throwaway Postgres.

**Blocked by:** steps 3 and 4

### ✅ 6. Document the Eval Token in the README

**Proves:** a reader can get a test token by copying a command.

**Files**
- modify `README.md`: the "Getting a test token" section, and the city sentence under signup

**Build:** the `curl` command in the same form as the signup one, which fields are required, the six
cities, that the token does not expire, and the limit of 200 calls an hour. Under signup, say that
capitals in the city do not matter.

**Verify:** run the command exactly as written against a local server. ⚠ **a person must** run it against
the Neon dev database.

**Blocked by:** step 5

---

## A person must run

- [x] The README's command against the Neon dev database: after step 6.
- [x] After the first deploy, set `FORWARDED_ALLOW_IPS` to the host's proxy, then check that two different
      networks are counted separately and that a made-up `X-Forwarded-For` header does not avoid the limit.
      See the first two traps in the Design Record.

## Not in this plan

- **Using the token on `/mcp`:** the MCP slice.
- **The Eval script that calls this endpoint:** the Evals slice.
- **Choosing the host and its settings:** the deployment slice.
