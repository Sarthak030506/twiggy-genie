---
paths:
  - "apps/backend/app/services/**"
---

# Services and Guardrails

`app/services/` holds every business rule. REST routes, MCP Tools and Genie all reach the database through it, so a rule written here applies to every caller.

## The Guardrails

| Guardrail | Enforced in | Rule |
|---|---|---|
| Allergen | add to Cart; rechecked at preview and place | Reject when the Dish's allergens overlap the Profile's |
| Diet | same | `veg`: Dish `veg_type` is `veg`. `eggetarian`: `veg` or `egg`. `jain`: `jain_friendly` is true. `nonveg`: any |
| Closed Restaurant | add to Cart, place | Reject when `is_open` is false |
| Confirmation ID | place | Must be this Customer's, for this exact Cart, unexpired, unused |
| High-Value Acknowledgement | preview flags it, place enforces it | Total above Rs 2,000 needs the explicit acknowledgement |

Recheck at preview and at place, not only at add: the Profile can change after a Dish is already in the Cart.

## How a Guardrail rejects

Raise a domain exception that carries a Reason Code (for example `ALLERGEN_BLOCKED`, `DIET_BLOCKED`, `RESTAURANT_CLOSED`, `CONFIRMATION_INVALID`, `HIGH_VALUE_ACK_REQUIRED`) and a short message. Routes and Tools translate it; they never decide it.

Never return a "soft" success with a warning for a Guardrail. The Dish is in the Cart or it is not.

## Shape of a service function

- Takes the Customer (resolved from the Bearer Token by the caller) and plain arguments.
- Never imports FastAPI or the MCP SDK.
- Never takes an address or a user id from its caller's input.
- Time-dependent logic takes `now` as a parameter, so the Simulator and Confirmation ID expiry can be tested without waiting.

## Every Guardrail has tests

Each one needs at least a test that it blocks and a test that it allows. An untested Guardrail is assumed broken.
