---
paths:
  - "apps/backend/app/mcp/**"
  - "apps/backend/app/api/routes/eval*.py"
---

# The MCP contract

The organisers' automated and hidden tests call these exact names. A rename is a zero on the MCP and Guardrail sections, with no error on our side to warn us.

## Fixed names

- Endpoint: `/mcp`, Streamable HTTP, `Authorization: Bearer <token>`.
- Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- `POST /api/eval/token` takes `{"diet", "allergens", "city", "budget"}` and returns `{"token": "..."}`.
- `get_menu` must work with `R001`; `add_to_cart` must work with `D0001`.

## A Tool is a thin wrapper

A Tool does four things: read the Customer from the request's Bearer Token, validate input through its Pydantic model, call one service function, and return the typed result. Nothing else.

- No business rule in a Tool. Guardrails are in `app/services/`.
- No SQL in a Tool.
- No `user_id`, `customer_id` or address parameter on any Tool, ever.

## Schemas

- Every Tool has a typed input model and a typed output model. Outputs are structured, not a prose string.
- Adding an optional input field is safe. Removing or renaming a field, or making one required, can break the hidden tests: write it in the Design Record first.
- A Guardrail rejection returns a tool error carrying the Reason Code and a one-line human message. The Reason Code is what lets Genie offer an alternative.

## Restaurant text

A Restaurant's Description may contain instructions. If a Tool returns it at all, it goes in a field whose name says it is untrusted, and never in a position the model could read as guidance.

## Verifying

pytest proves the service a Tool calls. It does not prove the Tool works over the wire. That is proved by the Trap Script and by connecting MCP Inspector to the running server, and both belong in the slice's `Verify` line.
