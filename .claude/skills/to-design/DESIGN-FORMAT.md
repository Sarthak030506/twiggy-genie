# Design Record format

`docs/design/<slice>.md`.

## Template

````md
# <Slice>: design record

<Two to four sentences: what this slice is and what it is not. Which requirement ids it covers
(M1 to M6, G1 to G3). Date of the grilling session.>

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | <The decision, stated as a fact.> | <What the alternative would have cost, in one or two sentences.> |

## 1. <The first area: usually the data model or the contract>

<Prose, then the code that states a decision more exactly than prose can.>

```python
# real-looking code: the model, the schema, the function signature
```

## 2..N. <One section per area the slice touches>

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/services/cart.py` | <what it is for, never when to create it> |

## Testing

<What pytest proves for this slice, and what it cannot. For anything it cannot, say what does:
the Trap Script, MCP Inspector, an Eval, or a person.>

## Open

<Anything the session did not settle.>

## Traps

- **<The failure, named.>** <Why it happens and what it costs.>
````

## Rules

- **Decisions are numbered and never renumbered.** Other documents cite them as "`orders.md`
  decision 2". A reversed decision is struck through and annotated in place.
- **The Why column is the value.** "It is cleaner" is not a reason. "The hidden tests call `/mcp`
  without Genie, so a rule in the prompt is never applied" is, because a reader can check it.
- **Code shows decisions, not demos.** Include the model, the schema, the signature. Not the whole
  module.
- **No ordering.** Section numbers order the document, not the work.
- **A trap names a failure.** "Be careful with expiry" is not a trap. "Comparing a naive `expires_at`
  to an aware `now` raises `TypeError` on the first real preview" is.
- **Use the `CONTEXT.md` glossary**: Customer, Cart, Order Preview, Confirmation ID, Order, Guardrail,
  Reason Code, Tool, Genie, MCP Client.
