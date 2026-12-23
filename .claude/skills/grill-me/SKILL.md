---
name: grill-me
description: Grilling session that stress-tests a plan for one slice of Twiggy Genie against the fixed contract, the Guardrails and the glossary, and updates CONTEXT.md and docs/adr/ as decisions settle. Use before building any slice, when the user wants a design challenged, or on any "grill" trigger phrase.
---

<what-to-do>

Interview me about every aspect of this slice until we share one understanding of it. Walk each
branch of the design, resolving decisions that depend on each other one at a time. For each
question, give your recommended answer.

Ask **one question at a time** and wait for the reply.

If a question can be answered by reading the repo, `docs/DECISIONS.md` or `data/`, read it instead
of asking.

**Write no code until the design is agreed.** No implementation, no scaffolding, no sketch. The
design may be three sentences; it is still agreed first.

**Keep it short.** This is a five-day build. A grill for one slice should take about ten minutes
and rarely more than eight questions. Stop when the remaining questions would not change the code.

</what-to-do>

<supporting-info>

## Where things live

```
CONTEXT.md           the glossary, source of truth for words
CLAUDE.md            rules for agents
docs/DECISIONS.md    stack, scope and decisions already made
docs/adr/            decision records, numbered
docs/design/         Design Records, one per slice
docs/plans/          Implementation Plans, one per slice
```

Read `CONTEXT.md` and `docs/DECISIONS.md` before the first question. Do not re-ask anything
`docs/DECISIONS.md` already settles; challenge it only if the slice exposes a real problem with it.

## During the session

### Challenge against the glossary

If the user uses a word that conflicts with `CONTEXT.md`, say so at once. The collisions that
matter here:

| If the user says | Ask which they mean |
|---|---|
| "order" | a **Cart**, an **Order Preview**, or a placed **Order**? |
| "token" | a **Bearer Token**, an **Eval Token**, or model tokens? |
| "agent", "assistant" | **Genie**, or an **MCP Client**? |
| "confirm" | the Customer's yes to an **Order Preview**, or the **High-Value Acknowledgement**? |
| "budget" | the Profile's **Budget**, a limit in the request, or the Rs 2,000 threshold? |
| "test" | pytest, an **Eval**, the **Trap Script**, or the organisers' hidden tests? |

There is one kind of user: the **Customer**. If a plan introduces a vendor, an admin or a role, it
is out of scope; say so.

### Check the plan against what cannot move

Places a plan most often goes wrong in this project:

- **The contract.** `POST /api/eval/token`, `/mcp` and the eight Tool names are fixed. A plan that
  renames, nests or versions them fails the hidden tests.
- **Who the caller is.** The hidden tests call `/mcp` with their own client. A plan whose safety
  depends on Genie's prompt protects nothing. Ask: "does this still hold when Genie is not in the
  loop?"
- **Where the rule lives.** Guardrails belong in `app/services/`. A plan that checks an Allergen in
  a Tool or a route leaves the other callers unprotected.
- **Identity.** The Customer comes only from the Bearer Token. A plan with a `user_id` or address
  parameter is wrong.
- **Time.** Confirmation ID expiry and the Simulator depend on the clock. Ask how the plan is tested
  without waiting.
- **The data.** `spice_level` includes 0; `18:00-02:00` wraps midnight; eight Descriptions carry
  injections; Eval Tokens have a city but no address. Ask what the plan does in each case it touches.
- **Unattended until 31 Jan.** Anything that needs a background process, a manual restart, or a
  third-party free tier is a risk to the live link. Name it.

### Use concrete scenarios

Probe the edges with specifics: a Customer adds a Dish, then adds a peanut Allergen to their
Profile, then previews; a Confirmation ID used twice; the Cart edited between preview and place; a
Rs 2,400 Order with one "yes"; `add_to_cart` from a second Restaurant; a closed Restaurant's Dish
already in the Cart.

### Update CONTEXT.md inline

When a term is settled, update `CONTEXT.md` then, not at the end. Format:
[CONTEXT-FORMAT.md](./CONTEXT-FORMAT.md). It is a glossary only; decisions go in the Design Record
or an ADR.

### Offer ADRs sparingly

Offer one only when the decision is hard to reverse, surprising without context, and the result of a
real trade-off. Format: [ADR-FORMAT.md](./ADR-FORMAT.md). This project needs about three in total.

## Ending the session

End by handing off to `/to-design`, or by deliberately skipping it.

**Write a Design Record without being asked** when the session settled any of:

- a new or changed table (a migration)
- a Tool's input or output schema
- a contract endpoint
- a Guardrail's rule or Reason Code
- how Genie decides to ask versus act

Those are what the hidden tests and the interview examine. **Otherwise offer it and default to no**,
and go straight to `/to-plan`.

Do not write the record here. This Skill's outputs are `CONTEXT.md` edits and ADRs.

</supporting-info>
