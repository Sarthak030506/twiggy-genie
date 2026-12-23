# Auth and profile: implementation plan

**Design Record:** [`docs/design/auth-and-profile.md`](../design/auth-and-profile.md). This file adds
no decisions.

Completing this plan lets a Customer sign up, log in, log out, and read and update their Profile, and
gives every later route and `/mcp` one Bearer Token check. Covers M1. No migration is involved. Each
step ends with the check green and one local commit. Nothing is pushed.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design and plan are in git history before the code that follows them.

**Files**
- commit `CONTEXT.md`, `docs/design/auth-and-profile.md`, `docs/plans/auth-and-profile.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these three files and no secret.

**Blocked by:** none

### ✅ 2. Add the preset Areas

**Proves:** a city and an Area give coordinates, and an Area from another city is refused.

**Files**
- create `apps/backend/app/services/areas.py`
- test `apps/backend/tests/test_areas.py`

**Build:** the table under "Proposed Areas" below as a dictionary, and one function that takes a city
and an Area and returns the coordinates or raises an error.

**Verify:** the check. Tests: the cities are exactly the six in `data/restaurants.json`; every Area is
within 8 km of the middle of its city's Restaurants; an unknown city, and an Area from another city,
are refused.

**Blocked by:** step 1

### ✅ 3. Add a database session per request

**Proves:** code that commits can be tested without leaving rows behind.

**Files**
- modify `apps/backend/app/core/database.py`
- modify `apps/backend/tests/conftest.py`
- test `apps/backend/tests/test_database.py`

**Build:** `get_session()` yields one `AsyncSession` with `expire_on_commit=False` and closes it. The
`session` test fixture opens an outer transaction and joins the session to it with a savepoint, so a
commit inside a test is undone when the test ends.

**Verify:** the check, with every existing test still passing. New test: a row committed through one
fixture session is gone in the next.

**Blocked by:** step 1

### ✅ 4. Add the signup service

**Proves:** signup saves the Customer, Address, Profile and Bearer Token together, or nothing.

**Files**
- create `apps/backend/app/services/auth.py`
- modify `apps/backend/pyproject.toml`, `apps/backend/uv.lock`: add `argon2-cffi`
- test `apps/backend/tests/test_auth_service.py`

**Build:** `sign_up()` lowercases the email, hashes the password in a thread, looks up the Area, adds
the rows with the Customer first, commits, and returns the Bearer Token. A repeated email raises an
error of its own. See design decisions 1, 3, 4, 9 and 11.

**Verify:** the check. Tests: all four rows are saved, with the Area's coordinates and its name in the
Address text; the password and token are stored only as hashes; the token expires in 30 days; the same
email in different capitals is refused; a signup that fails part-way leaves no rows.

**Blocked by:** steps 2 and 3

### ✅ 5. Add login, logout and the Bearer Token lookup

**Proves:** a Bearer Token identifies exactly one Customer until it expires or is logged out.

**Files**
- modify `apps/backend/app/services/auth.py`
- test `apps/backend/tests/test_auth_service.py`

**Build:** `log_in()` checks the password and returns a new Bearer Token. `log_out()` deletes the token
it is given. `find_customer_id()` is the function in design section 3.

**Verify:** the check. Tests: a wrong email and a wrong password raise the same error; a Customer with
no password cannot log in; each login gives a different token; logging out one leaves the other
working; an unknown and an expired token find nobody; a token with a blank `expires_at` still works.

**Blocked by:** step 4

### ✅ 6. Add the auth and Areas endpoints

**Proves:** a caller can sign up, log in and log out over HTTP, and a bad token gets 401.

**Files**
- create `apps/backend/app/core/auth.py`
- create `apps/backend/app/api/schemas/auth.py`
- create `apps/backend/app/api/routes/auth.py`, `apps/backend/app/api/routes/areas.py`
- modify `apps/backend/app/main.py`
- modify `apps/backend/pyproject.toml`, `apps/backend/uv.lock`: add `email-validator`
- modify `apps/backend/tests/conftest.py`: an HTTP client that uses the test's session
- test `apps/backend/tests/test_auth_routes.py`

**Build:** the dependency reads the `Authorization` header and calls `find_customer_id()`. The schemas
are those in design section 2; they forbid unknown fields and take the allowed Diets and Allergens
from the models. The routes call the services and turn their errors into the status codes in design
section 1.

**Verify:** the check. Tests: signup, login and logout through HTTP; 401 for a missing, malformed,
unknown, expired and logged-out token; 409 for a repeated email; 422 for missing `allergens`, a
misspelt field, a 7-character password and an Area from another city. Then real requests to a running
server on a throwaway Postgres.

**Blocked by:** step 5

### ✅ 7. Add the Profile service

**Proves:** an update changes only what was sent, and a new Address leaves the old one unchanged.

**Files**
- create `apps/backend/app/services/profile.py`
- test `apps/backend/tests/test_profile_service.py`

**Build:** one function returns a Customer's Profile and current Address. Another applies the changed
fields and commits; a changed Address is a new row that the Profile then points to.

**Verify:** the check. Tests: changing the Allergens leaves the other fields alone; a null Budget clears
it; a changed Address adds a row and the old row is identical; updating one Customer leaves another's
Profile unchanged.

**Blocked by:** step 4

### ✅ 8. Add the Profile endpoints

**Proves:** a Customer reads and updates only their own Profile over HTTP.

**Files**
- create `apps/backend/app/api/schemas/profile.py`
- create `apps/backend/app/api/routes/profile.py`
- modify `apps/backend/app/main.py`
- test `apps/backend/tests/test_profile_routes.py`

**Build:** `GET` and `PATCH /api/profile`, using the dependency from step 6. The update schema passes on
only the fields that were sent, and accepts null for Budget alone.

**Verify:** the check. Tests: two Customers each see only their own Profile; no token gives 401; a
`customer_id` in the body, a misspelt field and a null Diet each give 422. Then real requests to a
running server on a throwaway Postgres.

**Blocked by:** steps 6 and 7

### ✅ 9. Document auth in the README

**Proves:** a reader can get a Bearer Token by copying a command.

**Files**
- modify `README.md`

**Build:** the signup and login commands, how to use the token in an MCP Client, that it lasts 30 days,
and the known gaps in design decision 10.

**Verify:** run each command exactly as written against a local server. ⚠ **a person must** sign up and
log in against the Neon dev database.

**Blocked by:** step 8

---

## Proposed Areas

Coordinates are approximate neighbourhood centres, written from general knowledge and not taken from a
map service. Each was checked against `data/restaurants.json`: all are within 7.2 km of the middle of
their city's Restaurants and have at least two open Restaurants within 5 km.

| City | Areas (lat, lng) |
|---|---|
| Bengaluru | Indiranagar (12.9784, 77.6408), Koramangala (12.9352, 77.6245), Jayanagar (12.9299, 77.5826), Malleshwaram (13.0031, 77.5643) |
| Mumbai | Bandra West (19.0596, 72.8295), Andheri East (19.1155, 72.8727), Dadar (19.0178, 72.8478), Powai (19.1176, 72.9060) |
| Delhi | Connaught Place (28.6315, 77.2167), Karol Bagh (28.6514, 77.1907), Lajpat Nagar (28.5677, 77.2433), Civil Lines (28.6814, 77.2226) |
| Hyderabad | Banjara Hills (17.4156, 78.4347), Himayatnagar (17.4000, 78.4867), Secunderabad (17.4399, 78.4983), Charminar (17.3616, 78.4747) |
| Pune | Shivajinagar (18.5308, 73.8475), Koregaon Park (18.5362, 73.8940), Kothrud (18.5074, 73.8077), Camp (18.5150, 73.8780) |
| Chennai | T. Nagar (13.0418, 80.2341), Anna Nagar (13.0850, 80.2101), Mylapore (13.0368, 80.2676), Egmore (13.0732, 80.2609) |

## A person must run

- [x] Look over the proposed Areas: before step 2.
- [ ] Sign up and log in against the Neon dev database, with the README's commands: after step 9.

## Not in this plan

- **`POST /api/eval/token` and each city's default coordinates:** the Eval Token slice.
- **The Bearer Token check on `/mcp`:** the MCP slice, using `find_customer_id()` from step 5.
- **Signup, login and Profile screens:** the web slice.
- **Diet and Allergen Guardrails:** the Cart and Order slices.
- **Test logins on the live site:** after the first deploy.
