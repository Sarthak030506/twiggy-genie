# Auth and profile: design record

Signup, login, logout, reading and updating the Profile, and the Bearer Token check that every other
route and `/mcp` will use. Covers M1. It does not include `POST /api/eval/token`, the website's
forms or any Guardrail, and it needs no migration: the tables exist already (`data-models.md`).
Grilled on 24 Dec 2026.

Token format, password hashing and "the Customer comes only from the Bearer Token" were settled
earlier in `docs/DECISIONS.md` and `CLAUDE.md`.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | Signup takes everything in one request: email, password, Address, Diet, Allergens and an optional Budget. Customer, Address, Profile and Bearer Token are saved together or not at all. | If a Customer could exist without a Profile, the Allergen and Diet Guardrails would have nothing to check, and every service would need a "no Profile yet" case. Forgetting it once lets a peanut Dish through. The cost is a longer form. |
| 2 | Allergens must be sent at signup, even as `[]`. | If the field were optional, a frontend bug that dropped it would silently record "no allergies". |
| 3 | An Address is a city, ~~an Area from a short preset list~~ any Area, and typed flat and street. **Changed 24 Dec 2026:** only the city must be on our list. An Area that is not preset uses its city's centre. The backend looks up the coordinates from the Area and never accepts them from the caller. | The ETA needs coordinates and there is no geocoding service. Accepting them from the caller would let anyone fake a shorter ETA. The cost is that ETA is measured from the Area's centre, not the house. Changed because the dataset gives cities but no Areas, so refusing a real one like Manibag in Pune was our own invention. The cost is a rougher ETA for an unlisted Area, and a misspelt one is not noticed. |
| 4 | The Area's name is saved inside the Address text, not in its own column. | Nothing reads the Area after the coordinates are known, so a column would be a migration with no use. The cost is that an edit form cannot pre-select the old Area. |
| 5 | A login's Bearer Token lasts 30 days. An Eval Token does not expire. | A leaked token stops working by itself. An expiring Eval Token could fail the organisers' tests for no gain. The cost is replacing the token in an MCP Client every 30 days. |
| 6 | Each login creates its own Bearer Token, and logout deletes only the one it was called with. | Logging out of the website must not break Claude Desktop when it uses a token from a separate login. |
| 7 | A Profile update sends only what changed. A changed Address is sent whole (city, Area, flat and street) and saved as a new row. | Sending the whole Profile each time would make a Customer pick their Area again just to change their Budget (decision 4). The new row follows ADR `0002`. |
| 8 | A Customer gets a Bearer Token for an MCP Client by calling login again. There is no separate endpoint for it. | One endpoint fewer to build and explain. It also means a stolen token cannot create more tokens, so deleting it is enough. |
| 9 | Passwords need at least 8 characters. Emails are stored in lowercase, one Customer each. A failed login gives one message for a wrong email or a wrong password. | Without lowercasing, `Asha@x.com` and `asha@x.com` become two Customers. |
| 10 | No password reset, email verification or limit on login attempts. The README lists them as known gaps. | The first two need an email service that must run unattended until 31 Jan, and no requirement asks for any of the three. |
| 11 | The service function that changes data commits it, before it returns. Added while planning, 24 Dec 2026. | The commit then happens before any answer is sent, whether a route or a Tool called the service. The usual FastAPI pattern of committing in the session dependency runs after the response: see Traps. The cost is that tests need a fixture that can undo a commit. |

## 1. Endpoints

The session settled the behaviour. The paths below are proposed here; none is part of the fixed
contract.

| Endpoint | Bearer Token | Does |
|---|---|---|
| `POST /api/auth/signup` | no | creates the Customer and returns `{"token": "..."}` |
| `POST /api/auth/login` | no | returns a new `{"token": "..."}` |
| `POST /api/auth/logout` | yes | deletes the token it was called with |
| `GET /api/profile` | yes | returns the Profile with its current Address |
| `PATCH /api/profile` | yes | changes the fields that were sent |
| `GET /api/areas` | no | lists each city's preset Areas, as suggestions for the signup form |

A missing, unknown or expired token gives 401. An email already in use gives 409. A bad value, such as
a city that is not on our list, gives 422.

## 2. Request shapes

```python
class AddressIn(BaseModel):
    city: str
    area: str       # any neighbourhood (decision 3)
    street: str     # flat and street, typed by the Customer

class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    address: AddressIn
    diet: Diet
    allergens: list[Allergen]          # no default, so it must be sent (decision 2)
    budget: int | None = Field(default=None, ge=0)
```

The Address is stored as `text="Flat 4, 12th Main, Indiranagar"`, with the city and coordinates in
their own columns.

## 3. Who is calling

```python
async def find_customer_id(session: AsyncSession, token: str) -> uuid.UUID | None:
    """The Customer this Bearer Token belongs to, or None if it is unknown or expired."""
```

One service function answers this for the REST routes and for `/mcp`, so the two cannot disagree. A
blank `expires_at` means the token never expires.

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/services/auth.py` | signup, login, logout and `find_customer_id` |
| `apps/backend/app/services/profile.py` | reading and updating the Profile, adding an Address |
| `apps/backend/app/services/areas.py` | the preset Areas, each city's centre, and their coordinates |
| `apps/backend/app/core/auth.py` | the FastAPI dependency: reads the header, calls the service, gives 401 |
| `apps/backend/app/core/database.py` | gains one database session per request |
| `apps/backend/app/api/routes/`, `app/api/schemas/` | the endpoints and shapes above, with no rules in them |

Two new dependencies: an argon2 library, and `email-validator`, which `EmailStr` needs.

## Testing

pytest proves, against the throwaway Postgres: a failed signup leaves no rows behind; signup without
`allergens` is refused; an expired or logged-out token gives 401; logging out one token leaves the
Customer's others working; one Customer's token never returns another's Profile; a changed Address
adds a row and leaves the old one unchanged. Expiry is tested by saving a token whose `expires_at` is
already past, so no test waits.

It does not prove that a Bearer Token works from a real MCP Client. A person checks that with MCP
Inspector once `/mcp` exists.

## Open

- The final Area list. `docs/plans/auth-and-profile.md` proposes four per city for review.
- What happens to a Cart when the Customer moves to another city. The Cart would hold Dishes from a
  Restaurant in the old one. Decided in the Cart slice.
- The Address text of an Eval Token Customer, who has only a city. Decided in the Eval Token slice.

## Traps

- **A misspelt field in an update looks like success.** Pydantic ignores unknown fields, so sending
  `allergen` instead of `allergens` would return 200 and save nothing. The request shapes must forbid
  unknown fields.
- **"Not sent" and "sent as null" look the same in an update.** Both read as `None`. A null Budget
  means "clear it", but a null Diet would break the `NOT NULL` column and give a 500. Read which
  fields were sent (`model_fields_set`), and refuse null for everything except Budget.
- **argon2 blocks the whole server.** It is slow on purpose and is not async, so calling it directly
  stops every other request until it finishes. Run it in a thread.
- **Checking the email first does not prevent duplicates.** Two signups at once both pass the check.
  The unique constraint refuses the second, and that error must become a 409, not a 500.
- **A commit in the session dependency can lie to the Customer.** FastAPI runs a dependency's code after
  `yield` once the response has been sent (checked on 0.168.4), so a failed commit there would follow a
  success message. Commit in the service (decision 11).
- **A token pasted into the README dies before judging ends.** One made on 27 Dec expires on 26 Jan,
  and the live link must last until 31 Jan. The README must show the login command instead.
- **An Area far from the Restaurants ruins every ETA.** Each city's Restaurants spread about 9 to
  12 km from their middle, so an Area should sit well inside that.
- **A value can pass the request shape and still be refused by Postgres.** A Budget above 2,147,483,647
  or a NUL character in the street gave a 500. The request shapes now refuse both with a 422, so a new
  text or number field needs the same limits.
