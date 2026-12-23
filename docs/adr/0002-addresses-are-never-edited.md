# Addresses are never edited, only added

An Address is its own row, and the Profile, Order Preview and Order each point to one. Moving, or
fixing a typo, adds a row and repoints the Profile. Past Orders therefore keep the Address they went
to without copying it, and a change of Address after a preview shows up as two different ids.

## Considered options

- **Address columns on the Profile only.** Fewer tables, but moving house rewrites every past Order.
- **Copying the address text into each Order Preview and Order.** Also correct, but it repeats the
  same data and gives no list of a Customer's Addresses.

## Consequences

- The database does not stop an `UPDATE` on `addresses`. Service code must never issue one.
