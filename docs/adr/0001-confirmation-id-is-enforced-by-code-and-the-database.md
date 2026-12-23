# The Confirmation ID is enforced by code and the database, against a frozen Cart

Any MCP Client can call `place_order` without Genie, so a rule in Genie's prompt protects nothing.
Each Order Preview is therefore a stored row whose random id is the Confirmation ID, holding a frozen
copy of the Cart, an expiry and a used time. `place_order` succeeds only if that row belongs to the
Customer, is unexpired and unused, and its copy still matches the Cart. `orders.order_preview_id` is
unique, so the database refuses a second Order even if two calls race.

## Considered options

- **A version number on the Cart.** A smaller comparison, but every piece of code that edits a Cart
  must raise it, and forgetting once breaks the rule with no error.

## Consequences

- A Customer who changes the Cart and changes it back can still use the old Confirmation ID until it
  expires. It is the same Cart they agreed to.
