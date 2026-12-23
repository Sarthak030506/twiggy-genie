# Seed script: implementation plan

**No Design Record.** Planned from [`docs/DECISIONS.md`](../DECISIONS.md), "Users and data" and
"Dataset notes".

Completing this plan puts the 120 Restaurants and 3,000 Dishes in the Neon dev database: the data part
of M2. It adds the app's shared database engine, which the script is the first code to use. No
migration is involved. Each step ends with the check green and one local commit. Nothing is pushed.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the plan is in git history before the code that follows it.

**Files**
- commit `docs/plans/seed-script.md`, `docs/DECISIONS.md`, `docs/plans/data-models.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these three files and no secret.

**Blocked by:** none

### ✅ 2. Add the shared database engine

**Proves:** the app has one async engine, and code that needs it stops with a clear message when
`DATABASE_URL` is empty.

**Files**
- create `apps/backend/app/core/database.py`
- test `apps/backend/tests/test_database.py`

**Build:** `get_engine()` creates the async engine from the app settings the first time it is called and
returns the same one after that. Importing the module connects to nothing, so the app still starts
without a database.

**Verify:** the check. Tests: an empty `DATABASE_URL` raises an error that names it; two calls return the
same engine. Neither test connects to anything or reads the real `DATABASE_URL`.

**Blocked by:** step 1

### ✅ 3. Write the seed script

**Proves:** the whole dataset loads exactly as given, and running the script again overwrites changed
rows without adding any.

**Files**
- create `apps/backend/scripts/seed.py`
- delete `apps/backend/scripts/.gitkeep`
- test `apps/backend/tests/test_seed.py`
- modify `README.md`: the migration and seed commands under Setup

**Build:** one function takes a session and a list of Restaurants and Dishes, and inserts each row or
overwrites the one with the same id, Restaurants first. `main()` reads `data/restaurants.json` and
`data/dishes.json`, calls it in a single transaction, and prints the database host and the two final
counts, never the URL or password.

**Verify:**
- the check. Tests, on a few sample rows: every field is stored as given, including `spice_level` 0,
  a closed Restaurant and an injected Description; a second run adds no rows; a second run restores a
  changed price and changed Allergens; an Order Item keeps its price when its Dish is overwritten.
- a one-off run of the real script, twice, against a throwaway Postgres: 120 Restaurants and 3,000
  Dishes each time, identical to the JSON. A run with one bad Dish leaves the database unchanged.

**Blocked by:** step 2

### 4. Seed the Neon dev database

**Proves:** the dataset is on Neon.

**Files:** none

**Build:** nothing.

**Verify:** ⚠ **a person must** run the script against the Neon dev database and see 120 Restaurants and
3,000 Dishes. The command is below.

**Blocked by:** step 3

---

## A person must run

- [ ] `uv run --directory apps/backend python -m scripts.seed`: after step 3. Use `-m`, because
      `python scripts/seed.py` cannot find the `app` package.

## Not in this plan

- **The session each request uses:** the auth slice, the first code with a route that needs one.
- **Customers, Profiles and test logins:** the auth slice. The script loads Restaurants and Dishes only.
- **Search and menus:** the commerce slice.
- **The production database:** at the first deploy, the same script run by a person.
