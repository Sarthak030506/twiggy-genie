---
paths:
  - "apps/backend/alembic/**"
  - "apps/backend/app/models/**"
---

# Models and migrations

The live link must run unattended until 31 Jan 2027, so the production database is changed carefully and by a person.

## Order of operations

1. Change the model in `app/models/`.
2. Generate the migration with `alembic revision --autogenerate`, then read the generated file. Autogenerate misses renames and some type changes.
3. Apply it to the Neon **dev** database and run the seed script.
4. Exercise the affected endpoint or Tool.
5. Only then apply to production, as a deliberate step.

`alembic revision` and `alembic upgrade` ask for permission; `alembic downgrade` is denied. An agent stops and hands these to a person.

## Rules

- Dataset ids are primary keys exactly as given: `R001`, `D0001`. Never generate replacements.
- Every Cart, Order Preview, Order and Conversation row has a non-null Customer foreign key. Isolation depends on it.
- Never edit a migration that has been applied to production. Add a new one.
- A new column on an existing table is nullable or has a default, so the migration succeeds on a table that already has rows.
- The seed script is idempotent: running it twice leaves 120 Restaurants and 3,000 Dishes, not 240 and 6,000.

## Known oddities in the data

- `spice_level` ranges from 0 to 5, although the dataset README says 1 to 5.
- `open_hours` of `18:00-02:00` wraps past midnight. `is_open` is the authority on whether a Restaurant takes Orders.
- `allergens` is a list in the JSON and `;`-separated in the CSV. Seed from the JSON.
