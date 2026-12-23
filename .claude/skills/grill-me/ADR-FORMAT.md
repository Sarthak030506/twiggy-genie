# ADR format

ADRs live in `docs/adr/`, numbered in order: `0001-slug.md`, `0002-slug.md`. Find the highest
existing number and add one.

## Template

```md
# {Short title of the decision}

{One to three sentences: the context, what was decided, and why.}
```

An ADR can be one paragraph. Its value is recording that a decision was made and why.

## Optional sections

Add only when they earn their place.

- **Considered options**: when the rejected alternatives are worth remembering.
- **Consequences**: when a non-obvious downstream effect needs stating.

## When to write one

All three must hold:

1. **Hard to reverse.** Changing it later costs real time.
2. **Surprising without context.** A reader of the code would wonder why.
3. **A real trade-off.** There were alternatives, and one was chosen for reasons.

## What qualifies in this project

Expect about three in total. Likely candidates:

- The Confirmation ID is enforced in service code, not by the model.
- Own auth with hashed Bearer Tokens, over a hosted auth provider.
- Order Status is computed from the clock, with no background job.
- One deployment serving the API, `/mcp` and the web app, if that is what is chosen.

## What does not qualify

Naming already in `CONTEXT.md`, anything a linter enforces, library choices that are easy to swap,
and anything obvious from the code it produced.
