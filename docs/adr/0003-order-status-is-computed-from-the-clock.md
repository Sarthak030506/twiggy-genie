# Order Status is computed from the clock, not stored

The `orders` table has no status column. It holds `placed_at` and `cancelled_at`, and the Simulator
derives the Order Status from them when asked. The live link must run unattended until 31 Jan 2027,
and a background job that advances a stored status could stop without anyone noticing, leaving Orders
stuck.

## Consequences

- Orders cannot be filtered by status in SQL without repeating the Simulator's timings.
- Changing the Simulator's speed changes the status of Orders already in progress.
