---
name: implement
description: Execute an Implementation Plan from docs/plans/ for Twiggy Genie. Critiques the plan first, loads its steps as todos, then builds one step at a time with the check between each, and stops at any step only a person can run. Use when a plan is written and it is time to write code.
---

# Implement

Execute `docs/plans/<slice>.md`, one step at a time.

## Step 1: critique the plan before building

Read the plan and say where you disagree before writing code. Check:

- Does the code the plan describes still match what is in the tree?
- Does a `Verify` line claim pytest proves something it cannot? pytest does not prove a Tool works
  over the wire, does not exercise Genie, and does not run against Neon.
- Does any step rename, move or remove `POST /api/eval/token`, `/mcp` or one of the eight Tool names?
- Does any step put a Guardrail in a Tool, a route or the prompt, when it belongs in `app/services/`?
- Does any step accept a user id or a delivery address from the caller?
- Does any step put SQL or a business rule in `app/mcp/` or `app/api/routes/`?
- Does time-dependent code take `now` as a parameter so it can be tested?
- Is a step missing a ⚠ it should carry: a migration, a Tool change, anything in `app/agent/`?
- Does a step add an abstraction the slice does not need? The author must be able to explain every
  line; flag base classes, generic layers and patterns that serve no step in the plan.

**If you disagree, stop and say so.** Do not quietly build a different plan. If the plan was right
and you were wrong, say that in a sentence and continue.

## Step 2: branch

Work happens on a short branch named for the slice with a conventional prefix: `feat/`, `fix/`,
`docs/`, `chore/`. If the user is working directly on `main` for speed, say so once and carry on;
do not create a branch they did not ask for.

## Step 3: load the steps as todos

One todo per step, in the plan's order, titled as the step is. The plan's order is the build order.
If it needs changing, that is a Step 1 finding.

## Step 4: build, one step at a time

For each step:

1. Make the change the step describes, and only that.
2. Run its `Verify` line. At minimum the check:

   ```
   uv run --directory apps/backend ruff format .
   uv run --directory apps/backend ruff check .
   uv run --directory apps/backend pytest
   ```

3. Commit with `/commit`. One step, one commit.
4. Mark the todo complete and move on.

**Never batch steps.** The tree is green and committed between each, so a bad step is one revert
away.

**Never skip a red test to keep moving.** Do not delete it, skip it, mark it `xfail` or weaken its
assertion.

**New dependencies go in with `uv add`**, and `pyproject.toml` and `uv.lock` are committed together
in the same step.

## Step 5: stop at each ⚠

Some things are a person's to run: migrations against Neon, an Eval (it spends money), deploys, and
anything against the live URL. `.claude/settings.json` asks or denies for these.

When a step needs one, stop. Report what is built and green, say exactly what the person must run
and why you did not, then continue with any later step that does not depend on it, naming the ones
you skipped.

## Finishing

When every step a machine can do is done, hand off to `/land`. Do not push.

## Two things this project punishes

- **A green check is not a verified change.** Report three things: what was run, what could not be
  verified and why, and what a person must run.
- **A secret in a commit.** Never stage `.env`. Never paste a key into code, a test or a doc.
