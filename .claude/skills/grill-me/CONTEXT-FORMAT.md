# CONTEXT.md format

`CONTEXT.md` lives at the repo root. It is a glossary and nothing else: no implementation detail, no
decisions, no specs.

## Structure

```md
# Twiggy Genie: domain language

{One or two sentences on what the file is for.}

## {Group}

**Term**: One-sentence definition of what it IS.
_Avoid_: alias, alias

## Words that collide

| If someone says | Ask which they mean |

## Relationships

- One **A** has many **B**.

## Open terms: not yet decided

- **{Term}**: why it is undecided, and the instruction not to use it yet.
```

## Rules

- **Choose one word.** When several exist for a concept, pick the best and list the rest under
  `_Avoid_`. A glossary that lists synonyms without choosing is not a glossary.
- **One sentence per definition.** Say what the thing is, not how it works.
- **Write `_Avoid_` whenever a tempting wrong word exists.** Here the wrong word is usually the more
  natural one ("order" for a Cart, "agent" for an MCP Client).
- **Only project terms.** Retries, caching and timeouts are general engineering and do not belong.
- **Show relationships with cardinality**, using the bold terms.
- **Record open terms.** A needed but undecided term goes under "Open terms" with an instruction not
  to use it yet.
- **Never let it become a spec.** If you are describing behaviour, it belongs in a Design Record.
