---
name: to-plan
description: Turn a Design Record (or, for small work, docs/DECISIONS.md) into an Implementation Plan at docs/plans/<slice>.md, with ordered build steps, exact files and an honest verification line for each. Use when a slice of Twiggy Genie is agreed and the build order needs writing.
---

# To Plan

Write the **Implementation Plan** for one slice: `docs/plans/<slice>.md`.

Ordered steps, in dependency order, with exact file paths and what each step proves. This is the
file open during the build.

## The one rule

**An Implementation Plan may not contain a decision.**

If a sentence justifies something, it belongs in the Design Record. Reference the design; never
restate it. `See docs/design/orders.md decision 2.` is a complete sentence.

## Process

1. **Read the Design Record**, `docs/design/<slice>.md`. If there is none and the slice changes a
   table, a Tool schema, a contract endpoint, a Guardrail or Genie's ask-versus-act logic, stop and
   write it first with `/to-design`. Small, reversible work can be planned from `docs/DECISIONS.md`
   alone.
2. **Read `CONTEXT.md`** so step titles and names use the glossary.
3. **Break the slice into steps in dependency order.** Each step is one coherent change that ends
   with the check green and a commit. Prefer several thin steps to one thick one: each commit also
   counts toward the spread of commits the organisers look for.
4. **Give every step an honest `Verify` line.** See below.
5. **Write the file** using [PLAN-FORMAT.md](./PLAN-FORMAT.md), then report the step count and which
   steps a person must verify.

## The Verify line

The check (ruff format, ruff check, pytest) proves that code parses, lints and passes the unit
tests. It proves nothing about several layers, so a `Verify` line names what actually checks the
step:

| A step touching | Is verified by |
|---|---|
| `app/services/` (rules, Guardrails, Simulator) | the check: pytest covers these |
| `app/core/` auth, per-Customer isolation | the check, with an isolation test |
| `app/models/`, `alembic/` | ⚠ **a person**: apply to the Neon dev database, run the seed script, exercise the endpoint |
| `app/api/routes/` | the check for logic; a real request against the running server for wiring |
| `app/mcp/` | the Trap Script, then MCP Inspector against the running server. pytest does not prove a Tool works over the wire |
| `app/agent/` (Genie) | ⚠ **a person**: an Eval run. It calls a real model and costs money |
| `apps/web/` | `npm run build`, then ⚠ **a person** in a browser (or Playwright) |
| Deployment, env vars, the live URL | ⚠ **a person**: call the live `/mcp` and `/api/eval/token` |

A step whose only verification is "a person does it" is legitimate. Mark it with ⚠ so `/implement`
stops there and hands over, and does not claim it done.

## Naming

`docs/plans/<slice>.md`, matching the Design Record's filename. If a plan for the slice exists,
update it in place.
