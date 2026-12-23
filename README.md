# Twiggy Genie

Order food by chat. A commerce backend, an MCP server over it, and Genie, a web agent that orders through the same MCP tools.

Built for India AI Open, Round 2.

## Status

| Requirement | Status | Notes |
|---|---|---|
| M1 Auth and profile | Not started | |
| M2 Commerce API | Not started | |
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
uv run --directory apps/backend uvicorn app.main:app --reload
```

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

## More

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [docs/DECISIONS.md](docs/DECISIONS.md)
- [CONTEXT.md](CONTEXT.md): the glossary
