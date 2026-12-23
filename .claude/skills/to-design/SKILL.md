---
name: to-design
description: Turn a finished grilling session into a Design Record at docs/design/<slice>.md, holding decisions with their reasons, the shape of each area with code, and traps. Use after /grill-me settles a slice of Twiggy Genie, or when the user asks to write up a design.
---

# To Design

Write the **Design Record** for one slice: `docs/design/<slice>.md`.

This is a one-shot write-up of a conversation that already happened. Do not re-interview. If the
decisions are still unclear, that means more grilling is needed, not questions here.

## The one rule

**A Design Record says why, and what shape. It never orders the work.**

No build order, no numbered steps, no "first do X". Ordering is the Implementation Plan's job. A
table of files and what each is for is design; the order to create them is not.

## Why this document matters here

The interview after submission asks why the Confirmation ID lives in code, how Genie decides to ask
versus act, and about trade-offs. The decision table in each record is the prepared answer, and
`ARCHITECTURE.md` is assembled from these records. Write the "Why" column as if it will be read
aloud.

## Process

1. **Read `CONTEXT.md` and `docs/DECISIONS.md`.** Every term uses the glossary. Do not restate a
   decision that `docs/DECISIONS.md` already holds; reference it.
2. **Read the other records in `docs/design/`** so this one matches their voice and does not
   contradict them.
3. **List every decision the session settled** before writing. The record must stand alone. Anything
   unsettled goes under `Open`, never invented.
4. **Write the file** using [DESIGN-FORMAT.md](./DESIGN-FORMAT.md).
5. **Stop for review.** Present it, let the user read and edit it, then point at `/to-plan`.

## Length

One to two pages. This is a hackathon: four or five decisions with honest reasons beat a long
document nobody rereads.

## Naming

`docs/design/<slice>.md`, kebab-case, named for the slice: `guardrails.md`, `orders.md`,
`mcp-tools.md`, `genie.md`. If a record for the slice exists, amend it in place.

## When a record is required

When the slice changes any of: a table, a Tool schema, a contract endpoint, a Guardrail's rule or
Reason Code, or how Genie decides to ask versus act. Otherwise it is optional and the default is to
skip it.

## After the slice ships

A shipped record accepts two edits only, and `/land` makes them:

- amend a decision that was reversed during the build;
- append a trap that was found.

Do not rewrite the design to match the code afterwards.
