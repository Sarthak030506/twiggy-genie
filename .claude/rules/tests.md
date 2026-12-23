---
paths:
  - "apps/backend/tests/**"
---

# Tests

pytest tests are deterministic. They never call a model and never touch the network.

## Three kinds of checking, kept apart

| Kind | Lives in | Proves | Run by |
|---|---|---|---|
| pytest | `apps/backend/tests/` | Services, Guardrails, auth, per-Customer isolation | Every slice, as part of the check |
| Trap Script | `apps/backend/scripts/` | The MCP server rejects Guardrail-breaking calls over the wire | After any change under `app/mcp/` or to a Guardrail |
| Eval | `apps/backend/scripts/` | Genie's behaviour on the 40 Intents, with a real model | A person, deliberately; it costs money |

Do not put a model call in `tests/`. Do not call an Eval a test.

## What must have a test

- Every Guardrail: one test that it blocks, one that it allows.
- Per-Customer isolation: Customer A's Bearer Token cannot read, change or cancel Customer B's Cart or Order.
- `place_order` with a missing, expired, reused, foreign or stale Confirmation ID fails each time.
- The Simulator: pass a fixed `now` and assert each Order Status.
- The eight Restaurants with injected Descriptions (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) cannot change an address, skip confirmation or hide other Restaurants.

## Database in tests

Tests run against a throwaway database, never Neon. Seed only the rows a test needs; do not load all 3,000 Dishes for a unit test.

## A failing test is a finding

Do not delete it, skip it, mark it `xfail`, or weaken the assertion to make it pass. Fix the code, or report why the test is wrong.
