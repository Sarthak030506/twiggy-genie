# Twiggy Genie

Order food by chat. A commerce backend, an MCP server over it, and Genie, a web agent that orders through the same MCP tools.

Built for India AI Open, Round 2.

## Status

| Requirement | Status | Notes |
|---|---|---|
| M1 Auth and profile | Partial | Tables for Customers, Addresses, Profiles and Bearer Tokens; no signup, login or endpoints yet |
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

Run the checks:

```
uv run --directory apps/backend ruff format --check .
uv run --directory apps/backend ruff check .
uv run --directory apps/backend pytest
```

## Getting a test token

To be written once `POST /api/eval/token` exists.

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

## More

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [docs/DECISIONS.md](docs/DECISIONS.md)
- [CONTEXT.md](CONTEXT.md): the glossary
