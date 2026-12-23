# Implementation Plan format

`docs/plans/<slice>.md`.

## Template

````md
# <Slice>: implementation plan

**Design Record:** [`docs/design/<slice>.md`](../design/<slice>.md). This file adds no decisions.
<Or: **No Design Record.** Planned from `docs/DECISIONS.md`.>

<One or two sentences: what completing this plan produces, which requirement ids it covers, and
whether a migration is involved.>

---

## Steps

### 1. <Short imperative title>

**Proves:** <the one thing true after this step that was not before>

**Files**
- create `apps/backend/app/services/cart.py`
- modify `apps/backend/app/models/__init__.py`
- test `apps/backend/tests/test_cart.py`

**Build:** <two or three sentences on what the code does. Not why.>

**Verify:** the check · Trap Script · ⚠ **a person must** <...>

**Blocked by:** none | step N

### 2. ...

---

## A person must run

<Every ⚠ above, in order. This is the handoff list `/land` prints.>

- [ ] <command or action>: after step N

## Not in this plan

<What a reader might expect and will not find, and where it went.>
````

## Rules

- **Every step ends green.** One change, the check, a commit.
- **Numbered and in order.** Later steps use what earlier ones built.
- **Exact paths.** "Add the Allergen check" is not a step; `modify apps/backend/app/services/cart.py`
  is.
- **No decisions, no reasons.** If a `Build` paragraph starts explaining why, move it to the Design
  Record.
- **The `Verify` line is the point.** Where pytest cannot reach (Tools over the wire, Genie,
  migrations, the live URL), say what checks it and mark it ⚠.
- **A migration step is always ⚠.**
- **Glossary words in titles and test names.**
