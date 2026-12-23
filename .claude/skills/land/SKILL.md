---
name: land
description: Finish work on a slice of Twiggy Genie. Runs the check, reviews risky diffs, makes the two allowed Design Record edits, updates the feature status, and prints what a person must run. Never pushes, migrates or deploys. Use when a slice is built and ready to wrap up.
---

# Land

The end of a slice: everything a machine can do, and an honest list of what it cannot.

**This Skill never pushes, never migrates and never deploys.** The handoff list is the deliverable.

## 1. Verify: evidence before any claim

Run the check now, in this session, and read the output.

```
uv run --directory apps/backend ruff format --check .
uv run --directory apps/backend ruff check .
uv run --directory apps/backend pytest
```

If the web app changed, also `npm run build` in `apps/web`.

If anything fails, stop. Report the real output and fix it or hand it back. Nothing below happens on
a red tree.

## 2. Review: only where the risk is

List what the slice touched (`git diff --name-only` against where the slice started). Run a code
review if it touches any of:

| Path | Why |
|---|---|
| `apps/backend/app/services/**` | Guardrails live here; the hidden tests target them |
| `apps/backend/app/mcp/**` | the contract; a renamed Tool or field fails silently |
| `apps/backend/app/core/auth*`, token handling | per-Customer isolation |
| `apps/backend/alembic/**`, `app/models/**` | first real execution is against Neon |

Otherwise skip it and say so.

Then answer these for the diff, in one line each:

- Are `POST /api/eval/token`, `/mcp` and the eight Tool names unchanged?
- Does anything accept a user id or address from the caller?
- Is any Guardrail checked outside `app/services/`?
- Is any secret, key or `.env` content in the diff?

Findings go to the user. Never treat your own review as a gate you passed.

## 3. The two Design Record edits

If `docs/design/<slice>.md` exists, read it and ask:

- **Was a decision reversed during the build?** Strike it through and annotate it in place.
- **Was a trap found?** Append it.

Change nothing else in the record.

## 4. Update the status

- **`README.md` feature status table**: set the row for each requirement the slice touched (M1 to M6,
  G1 to G3, bonus) to done, partial or not started, with one line on what works.
- **`README.md` AI usage log**: add one line saying what was built with AI help in this slice. The
  submission requires this log.
- **`docs/plans/<slice>.md`**: tick the steps that are done.
- **`CLAUDE.md`**: add a rule only if the slice found a trap that applies beyond itself. Never a
  status paragraph.

## 5. Commit

Use `/commit`. Docs updates are their own commit, separate from code.

## 6. Report: three things, never one

```
Ran here
  ruff, pytest          41 passed, lint clean
  code review           ran: diff touches app/services/

Could NOT verify here, and why
  app/mcp/cart.py       pytest does not prove a Tool works over the wire
  alembic/0002_*        migrations run against Neon, a person's step

You must run
  alembic upgrade head            Neon dev, then the seed script
  the Trap Script                 against the running server
  MCP Inspector                   add_to_cart with D0001
  git push
```

Do not summarise as "done" or "tests pass" when the risky half could not be verified. Name what was
proved, what was not, and who proves it.
