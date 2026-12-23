# Data models: implementation plan

**Design Record:** [`docs/design/data-models.md`](../design/data-models.md). This file adds no
decisions.

Completing this plan produces the eleven tables, their tests and the first Alembic migration: the
storage part of M1 and M2. It involves a migration. Each step ends with the check green and one local
commit. Nothing is pushed.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design is in git history before any code that follows it.

**Files**
- commit `docs/design/data-models.md`, `docs/adr/0001-*.md`, `docs/adr/0002-*.md`,
  `docs/adr/0003-*.md`, `docs/plans/data-models.md`
- commit the edits to `CONTEXT.md`, `docs/DECISIONS.md`, `.gitignore`, `.claude/rules/tests.md`,
  `.claude/skills/grill-me/SKILL.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds no secret and does not include `docs/raw_info.md`.

**Blocked by:** none

### ✅ 2. Add Restaurant and Dish, tested on a throwaway Postgres

**Proves:** a test can write to a real Postgres that disappears afterwards, and a Dish with an unknown
Allergen is refused.

**Files**
- modify `apps/backend/pyproject.toml`, `apps/backend/uv.lock`: `sqlalchemy>=2.1`, `psycopg[binary]`;
  dev: `pixeltable-pgserver`
- create `apps/backend/app/models/base.py`, `apps/backend/app/models/catalogue.py`
- modify `apps/backend/app/models/__init__.py`
- create `apps/backend/tests/conftest.py`
- test `apps/backend/tests/test_catalogue_models.py`

**Build:** the shared base class and the two dataset tables. `conftest.py` starts one Postgres per test
run, creates the tables from the models (step 6 changes this), and gives each test a session that is
rolled back. It never reads `DATABASE_URL`. See Design Record decisions 1, 8 and 9.

**Verify:** the check. Tests: a Dish keeps `spice_level` 0 and its Allergens; an unknown `veg_type`,
an unknown Allergen and an unknown Restaurant are each refused.

**Blocked by:** step 1

### ✅ 3. Add Customer, Address, Profile and Bearer Token

**Proves:** an Eval Token Customer can exist without an email, and a Profile cannot hold an unknown
Diet or Allergen.

**Files**
- create `apps/backend/app/models/customer.py`
- modify `apps/backend/app/models/__init__.py`
- test `apps/backend/tests/test_customer_models.py`

**Build:** the four tables. See Design Record section 1 and decisions 5 and 8.

**Verify:** the check. Tests: two Customers without an email are accepted; a repeated email is refused;
an unknown Diet, an unknown Allergen and a negative Budget are each refused; a blank Budget is
accepted.

**Blocked by:** step 2

### ✅ 4. Add Cart, Order Preview and Order

**Proves:** the database refuses a second Cart for a Customer and a second Order from one Confirmation
ID.

**Files**
- create `apps/backend/app/models/ordering.py`
- modify `apps/backend/app/models/__init__.py`
- test `apps/backend/tests/test_ordering_models.py`

**Build:** the five tables. See Design Record section 2 and decisions 2, 3, 4, 6 and 7.

**Verify:** the check. Tests: a second Cart, a repeated Dish in a Cart, a quantity of 0 and a second
Order from one Order Preview are each refused; an Order Preview returns its frozen items and a
timezone-aware expiry; an Order Item keeps its price after the Dish's price changes; Carts, Order
Previews, Orders and Addresses all require a Customer.

**Blocked by:** step 3

### ✅ 5. Set up Alembic

**Proves:** Alembic finds all eleven tables, and stops with a clear message when `DATABASE_URL` is
empty.

**Files**
- modify `apps/backend/pyproject.toml`, `apps/backend/uv.lock`: `alembic`, and the ruff import setting
  for the `alembic/` folder
- create `apps/backend/alembic.ini`, `apps/backend/alembic/env.py`,
  `apps/backend/alembic/script.py.mako`
- delete `apps/backend/alembic/.gitkeep`

**Build:** `env.py` uses a connection passed in by a test when there is one, and otherwise connects
with `DATABASE_URL` from the app settings. `alembic.ini` holds no URL.

**Verify:** the check. `alembic current` with an empty `DATABASE_URL` exits with the message.
`alembic check` against a throwaway Postgres lists eleven new tables.

**Blocked by:** step 4

### ✅ 6. Generate the first migration and test it

**Proves:** the migration file builds exactly the tables the models describe, and the whole dataset
fits in them.

**Files**
- create `apps/backend/alembic/versions/<revision>_create_initial_tables.py`
- modify `apps/backend/tests/conftest.py`
- test `apps/backend/tests/test_migration.py`

**Build:** run `alembic revision --autogenerate -m "create initial tables"` with `DATABASE_URL` set to a
throwaway Postgres. Read the generated file against Design Record section 1, including every `CHECK`,
unique constraint and index. `conftest.py` then creates the tables by running the migration instead of
from the models.

**Verify:**
- ⚠ **a person must** approve the `alembic revision` command before it runs.
- the check: every earlier test now passes on migrated tables, and a new test finds no difference
  between the migration and the models.
- a one-off load of `data/restaurants.json` and `data/dishes.json` into a migrated throwaway Postgres
  gives 120 Restaurants and 3,000 Dishes. The script is not committed.

**Blocked by:** step 5

### ✅ 7. Apply the migration to Neon

**Proves:** the tables exist on Neon.

**Files:** none

**Build:** nothing.

**Verify:** ⚠ **a person must** apply the migration to the Neon dev database and see the revision
marked `(head)`. The commands are below.

**Blocked by:** step 6

### ✅ 8. Switch to async SQLAlchemy with asyncpg

**Proves:** the eleven tables and the migration work through `asyncpg` on Windows, with the models and
the migration file unchanged.

**Files**
- modify `apps/backend/pyproject.toml`, `apps/backend/uv.lock`: remove `psycopg[binary]`; add `asyncpg`
  and `sqlalchemy[asyncio]>=2.1`, which adds `greenlet`; dev: `anyio`, which runs the async tests
- modify `apps/backend/alembic/env.py`, `.env.example`
- modify `apps/backend/tests/conftest.py`, `apps/backend/tests/test_migration.py`,
  `apps/backend/tests/test_catalogue_models.py`, `apps/backend/tests/test_customer_models.py`,
  `apps/backend/tests/test_ordering_models.py`

**Build:** `env.py` opens an async engine and runs the migration through `run_sync`. The `engine` and
`session` fixtures become async, and so does every test that uses them. Tests that read attributes after
`expire_all()` use `refresh()` instead, as the Design Record's trap says. No assertion is weakened. See
Design Record decision 9.

**Verify:**
- the check, with the same 22 tests.
- `alembic upgrade head`, `current` and `check` against a throwaway Postgres.
- `git diff` shows no change under `app/models/` or `alembic/versions/`.

**Blocked by:** step 6. It does not depend on step 7, and step 7 does not wait for it.

---

## A person must run

- [x] Approve the `alembic revision` command: during step 6
- [x] Put the Neon dev database URL in `apps/backend/.env` as `DATABASE_URL=...`, using the direct
      connection string (the host without `-pooler`), edited as `.env.example` shows: after step 6
- [x] `uv run --directory apps/backend alembic upgrade head`: after step 6
- [x] `uv run --directory apps/backend alembic current`, which should print the revision and `(head)`
- [x] Approve step 8, the switch to async: before it is built

## Not in this plan

- **Seed script:** the next slice. Step 6 loads the dataset only as a check.
- **The app's own database connection and sessions** (`app/core/`): the seed slice, the first code to
  need them. They are async from the start.
- **Signup, login, Bearer Token lookup and `POST /api/eval/token`:** the auth slice.
- **Preset areas and default city locations:** the auth and Profile slice.
- **Search, Cart, Order Preview, Order and Guardrail rules:** the commerce and order slices.
- **Conversation tables:** the Genie slice, in their own migration.
- **The production database:** at the first deploy, as a separate step.
