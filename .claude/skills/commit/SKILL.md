---
name: commit
description: Write a conventional commit message and commit staged changes locally in the Twiggy Genie repo. Use when the user asks to commit or when a plan step is finished. Does not push.
---

# Git Commit

Inspect the staged changes, write a conventional commit message, and commit locally. **Never push.**

## Before committing: three checks

**1. No secrets.** Only `.env.example` is ever committed. Look at the staged diff for API keys,
database URLs with passwords, and Bearer Tokens, including inside tests and docs. A secret in git
history disqualifies the submission, and deleting it in a later commit does not remove it.

**2. `pyproject.toml` and `uv.lock` travel together.** If a dependency changed, both are in the same
commit.

**3. The check is green** when the commit touches code: ruff format, ruff check, pytest.

## Message format

```
<type>(<scope>): <short summary>

- what changed
- what else changed
```

**Types:** `feat` · `fix` · `refactor` · `test` · `docs` · `build` · `chore`

**Scopes:**

| Scope | Covers |
|---|---|
| `api` | REST routes and schemas, `apps/backend/app/api` |
| `auth` | signup, login, Bearer Tokens, Profile |
| `commerce` | search, menus, Cart, `apps/backend/app/services` |
| `orders` | Order Preview, Confirmation ID, Orders, Simulator |
| `guardrails` | Allergen, Diet, High-Value, closed Restaurant rules |
| `mcp` | the MCP server and Tools, `apps/backend/app/mcp` |
| `genie` | the agent, `apps/backend/app/agent` |
| `web` | `apps/web` |
| `evals` | the Eval script and Trap Script |
| `db` | models, migrations, seed script |
| `deps` | dependency changes and the relock |
| `build` | Dockerfile, deploy config |
| `docs` | `docs/`, `README.md`, `ARCHITECTURE.md`, `CONTEXT.md` |
| `tooling` | `CLAUDE.md`, `.claude/` |

Use the scope that owns the change. A commit that spans several probably wants splitting.

## Guidelines

- The summary line says the purpose, not the list of files.
- Bullets carry the specifics, and the reason when it is not obvious.
- One plan step, one commit. Small, frequent commits across the five days are what the organisers
  look for.
- No AI attribution in commits: no `Co-Authored-By` trailer and no tool names in the message. The
  author is the repo owner. AI use is recorded in the `README.md` usage log instead.
- **Do not push.**

## Workflow

1. `git status` and `git diff --staged`.
2. If nothing is staged, show what is available and stage the relevant files by name. Never
   `git add -A` without looking, and never `git add -f`.
3. Run the three checks.
4. Write the message.
5. Commit with a HEREDOC so formatting survives:

```bash
git commit -m "$(cat <<'EOF'
<type>(<scope>): <short summary>

- change 1
- change 2
EOF
)"
```

6. Confirm with `git status` and report the branch.
