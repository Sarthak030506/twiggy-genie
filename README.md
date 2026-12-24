# Twiggy Genie

Order food by chat. A commerce backend, an MCP server over it, and Genie, a web agent that orders through the same MCP tools.

Built for India AI Open, Round 2.

## Status

| Requirement | Status | Notes |
|---|---|---|
| M1 Auth and profile | Partial | Signup, login, logout, reading and updating the Profile, and `POST /api/eval/token` work over REST; no website screens yet |
| M2 Commerce API | Partial | Tables for Restaurants, Dishes, Carts, Order Previews and Orders, and a seed script for the dataset; no routes or services yet |
| M3 MCP server | Not started | |
| M4 Genie agent | Not started | |
| M5 Guardrails | Not started | |
| M6 Evals | Not started | |
| G1 Streaming and tool trace | Not started | |
| G2 Preference memory | Not started | |
| G3 Live order tracking | Not started | |
| Bonus: Hinglish | Not started | |
| Bonus: time-of-day suggestions | Not started | |
| Bonus: voice ordering | Not started | |

## Setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
cp .env.example apps/backend/.env
uv sync --directory apps/backend
```

Set `DATABASE_URL` in `apps/backend/.env`, then create the tables, load the dataset and start the app:

```
uv run --directory apps/backend alembic upgrade head
uv run --directory apps/backend python -m scripts.seed
uv run --directory apps/backend uvicorn app.main:app --reload
```

The seed script can be run again at any time. It overwrites the Restaurants and Dishes and touches nothing else.

With `make` installed there are shortcuts: `make migrate`, `make current`, `make seed`, `make run` and `make check`. Plain `make` lists them.

## Signing up and logging in

With the app running, these commands work in Git Bash, CMD, macOS and Linux. In PowerShell, use the forms at http://localhost:8000/docs instead.

Sign up. This returns a Bearer Token:

```
curl -X POST http://localhost:8000/api/auth/signup -H "Content-Type: application/json" -d "{\"email\": \"asha@example.com\", \"password\": \"choose-your-own\", \"address\": {\"city\": \"Bengaluru\", \"area\": \"Indiranagar\", \"street\": \"Flat 4, 12th Main\"}, \"diet\": \"veg\", \"allergens\": [\"peanut\"], \"budget\": 500}"
```

`allergens` must always be sent; use `[]` for none. `budget` is optional. `city` must be Bengaluru, Mumbai, Delhi, Hyderabad, Pune or Chennai, in any capitals. `area` can be any neighbourhood: a few well-known ones have their own coordinates, and any other is placed at the city's centre.

Log in. Each login returns a new Bearer Token:

```
curl -X POST http://localhost:8000/api/auth/login -H "Content-Type: application/json" -d "{\"email\": \"asha@example.com\", \"password\": \"choose-your-own\"}"
```

Read your Profile, with your token in place of `YOUR_TOKEN`:

```
curl http://localhost:8000/api/profile -H "Authorization: Bearer YOUR_TOKEN"
```

An MCP Client will use the same kind of token: once `/mcp` exists, set its URL to `/mcp` on this server and add the header `Authorization: Bearer YOUR_TOKEN`. Log in separately for each MCP Client, because logging out ends only the token it was called with. A token lasts 30 days; after that, log in again for a new one.

Known gaps: there is no password reset, no email verification and no limit on login attempts.

## Checks

Run the checks:

```
uv run --directory apps/backend ruff format --check .
uv run --directory apps/backend ruff check .
uv run --directory apps/backend pytest
```

## Getting a test token

`POST /api/eval/token` creates a fresh Customer and returns a Bearer Token for them, with no signup:

```
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d "{\"diet\": \"veg\", \"allergens\": [\"peanut\"], \"city\": \"Bengaluru\", \"budget\": 500}"
```

In PowerShell:

```
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/eval/token -ContentType "application/json" -Body '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

`diet` is `veg`, `eggetarian`, `jain` or `nonveg`. `allergens` must always be sent; use `[]` for none. `city` is one of the six above, in any capitals. `budget` is optional.

Use the token like any other: `Authorization: Bearer YOUR_TOKEN`. It does not expire. Each IP address can create 200 an hour; after that the answer is 429, with the seconds to wait in the `Retry-After` header.

## Test logins

To be added.

## Eval results

To be added.

## AI usage log

| Date | What | Tool |
|---|---|---|
| 23 Dec 2026 | Planning, stack research, repo skeleton, workflow skills and rules | Claude Code |
| 24 Dec 2026 | Data models, first migration and their tests | Claude Code |
| 24 Dec 2026 | Seed script, shared database engine and their tests | Claude Code |
| 24 Dec 2026 | Signup, login, logout and Profile endpoints, and their tests | Claude Code |
| 24 Dec 2026 | Eval Token endpoint, its rate limit and their tests | Claude Code |

## More

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [docs/DECISIONS.md](docs/DECISIONS.md)
- [CONTEXT.md](CONTEXT.md): the glossary
