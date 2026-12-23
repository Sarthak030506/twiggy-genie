# Data models: design record

The eleven tables behind Twiggy Genie and the first Alembic migration. It covers the storage part of
M1 and M2 and gives M3 and M5 what they need to enforce their rules. It does not include seeding,
auth, the Eval Token endpoint, services or Guardrails: those are later slices over these tables.
Grilled on 23 and 24 Dec 2026.

Related ADRs: `0001` (decisions 2 and 3), `0002` (decision 5), `0003` (decision 6).

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | Tests run on a throwaway local Postgres (`pixeltable-pgserver`, a dev dependency). The app and its migrations use Neon. | SQLite drops timezones, ignores foreign keys by default and has no arrays, so a green test there would prove little about Neon. Testing on Neon itself would need a network and could damage live data. |
| 2 | An Order Preview stores a frozen copy of the Cart as one JSONB column: dish id, name, unit price, quantity. `place_order` will compare it with the current Cart. | A version number on the Cart would be a smaller comparison, but every piece of code that edits a Cart must remember to raise it, and forgetting fails silently. The copy also records exactly what the Customer agreed to. |
| 3 | The Confirmation ID is the Order Preview's own random id, `used_at` marks it used, and `orders.order_preview_id` is unique. | The last part means that even if two `place_order` calls race, the database refuses the second Order. |
| 4 | One Cart per Customer, reused. Placing an Order deletes its Cart Items. | A new Cart per Order needs a status, and one query that forgets to filter on it shows Dishes already ordered. Orders and Order Previews already keep the history. |
| 5 | Addresses are their own table and rows are never edited. The Profile, Order Preview and Order each point to one. | Past Orders keep the address they really went to, with nothing copied. A changed address after a preview is found by comparing two ids. |
| 6 | Order Status is not stored. An Order holds `placed_at` and `cancelled_at`. | `docs/DECISIONS.md` derives status from time. A stored copy could disagree with it and would need a background job. |
| 7 | An Order Item copies the Dish's name and unit price. | A later price change must not rewrite a past Order. |
| 8 | Diet, `veg_type` and Allergens are text with `CHECK` constraints. | A typo such as `peanuts` would otherwise be stored happily and never match a Dish, so the Allergen Guardrail would let peanuts through. Postgres enum types do the same job but are awkward to change in a migration. |
| 9 | ~~Synchronous SQLAlchemy with `psycopg`.~~ **Reversed 24 Dec 2026:** async SQLAlchemy (`AsyncSession`) with `asyncpg` for all database code. `psycopg` is removed. Alembic runs its synchronous code over the same driver through `run_sync`. | ~~Easier to read and explain than async, and the load is small.~~ The author wants async, so one request waiting on the database does not hold up the others, and chose `asyncpg` for it. The app, Alembic and the tests share one driver, and it works on Windows' default event loop. The cost is that Neon's URL must be edited by hand: see Traps. |

## 1. Tables

| Table | Key | Holds |
|---|---|---|
| `customers` | uuid | email and password hash, both blank for an Eval Token Customer |
| `addresses` | uuid | Customer, city, text, lat, lng |
| `profiles` | Customer | current address, Diet, Allergens, Budget (may be blank) |
| `bearer_tokens` | SHA-256 hash | Customer, optional expiry |
| `restaurants` | `R001` | every dataset field |
| `dishes` | `D0001` | every dataset field |
| `carts` | Customer | Restaurant, blank while the Cart is empty |
| `cart_items` | Customer + Dish | quantity |
| `order_previews` | uuid, the Confirmation ID | Customer, Restaurant, address, frozen items, total, ETA, created, expires, used |
| `orders` | uuid | Customer, Order Preview (unique), Restaurant, address, total, ETA, placed, cancelled |
| `order_items` | Order + Dish | name, unit price, quantity |

Money is whole rupees, as in the dataset. All times carry a timezone.

## 2. Keys that enforce rules

```python
class Cart(Base):
    customer_id = mapped_column(ForeignKey("customers.id"), primary_key=True)   # one Cart each

class CartItem(Base):
    customer_id = mapped_column(ForeignKey("carts.customer_id"), primary_key=True)
    dish_id = mapped_column(ForeignKey("dishes.id"), primary_key=True)          # one row per Dish

class Order(Base):
    order_preview_id = mapped_column(ForeignKey("order_previews.id"), unique=True)
```

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/models/base.py` | the shared base class, constraint naming, the time type |
| `apps/backend/app/models/customer.py` | Customer, Address, Profile, Bearer Token |
| `apps/backend/app/models/catalogue.py` | Restaurant, Dish, and the allowed `veg_type` and Allergen values |
| `apps/backend/app/models/ordering.py` | Cart, Cart Item, Order Preview, Order, Order Item |
| `apps/backend/alembic/` | migration environment and versions |
| `apps/backend/tests/conftest.py` | the throwaway Postgres and a rolled-back session per test |

## Testing

The throwaway Postgres gets its tables by running the migration, not from the models, so the file that
will run on Neon is the one under test. pytest proves that the constraints above accept good rows and
refuse bad ones, and that the migration matches the models. It does not prove the migration works on
Neon: a person applies it there.

## Open

- Whether a Tool may list a Customer's addresses. Decided in the MCP slice. Until then the address
  comes from the Profile and is never a Tool parameter.
- What happens when an Order exceeds the Customer's Budget. The organisers have not answered.

## Traps

- **An edited address row rewrites history.** Nothing in the database stops an `UPDATE` on
  `addresses`. Services must insert a new row and repoint the Profile.
- **An address id does not prove ownership.** The foreign key accepts any Customer's address. Safe
  while the id only comes from the Customer's own Profile; it stops being safe if a Tool takes one.
- **A foreign key alone does not order inserts.** The models declare no `relationship()`, so adding a
  Customer and their Address together can insert the Address first and fail. Flush the parent first.
- **Item order breaks the Cart comparison.** Two lists with the same Dishes in a different order are
  unequal. Both sides must be sorted by dish id.
- **Autogenerate does not notice changed `CHECK` constraints.** Adding an Allergen to the model needs
  a hand-written migration.
- **Dish names repeat inside a Restaurant.** `R001` sells two `Rava Upma` at different prices, so a
  name never identifies a Dish.
- **A test that commits leaks its rows.** The `session` fixture undoes a test by rolling back, so a
  committed row stays for every later test. Tests of code that commits need a changed fixture.
- **Neon's connection string does not work as copied.** `asyncpg` refuses `sslmode` and
  `channel_binding` with a `TypeError`. Start the URL with `postgresql+asyncpg://` and replace
  everything after the `?` with `ssl=require`.
- **Use Neon's direct host, not the `-pooler` one.** `asyncpg` prepares its statements, and a pooler
  that shares connections between transactions can break that.
- **An `asyncpg` connection belongs to the event loop that opened it.** The tests share one engine, so
  `anyio_backend` in `conftest.py` has session scope to keep one loop for the whole run.
- **An expired object cannot reload itself in async code.** After `expire_all()`, or after a commit
  with the default settings, reading an attribute raises `MissingGreenlet`. Use
  `await session.refresh(row)`, and create sessions with `expire_on_commit=False`.
