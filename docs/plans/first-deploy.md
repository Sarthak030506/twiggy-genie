# First deploy: implementation plan

**No Design Record.** Planned from `docs/DECISIONS.md`, section "Deployment". This file adds no decisions.

Completing this plan puts the REST API and `/mcp` on a public Northflank URL, with a production database
on Neon. It finishes M3. There is no new migration: the existing one is applied to production. Docker is
not installed on the laptop, so the image is built for the first time on Northflank, in step 4.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the decisions and the plan are in git history before the files that follow them.

**Files**
- commit `docs/DECISIONS.md`, `docs/plans/first-deploy.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these two files and no secret.

**Blocked by:** none

### ✅ 2. Write the Dockerfile

**Proves:** the repo says how to build and start the backend, and the app starts without the dev
dependencies.

**Files**
- create `apps/backend/Dockerfile`
- create `apps/backend/.dockerignore`

**Build:** from `python:3.12-slim`, with uv copied in at a fixed version. Copy `pyproject.toml` and
`uv.lock`, run `uv sync --frozen --no-dev`, then copy `app/`. Run as a user that is not root.
`EXPOSE 8000`, and start one uvicorn process on `0.0.0.0:8000`. `.dockerignore` leaves out `.env`,
`.env.*`, `.venv`, `tests` and the caches.

**Verify:** the check. Then install with the same `uv sync` command into a temporary environment, start
uvicorn from it, and see `/health` return 200 and `/mcp` without a token return 401. The image itself is
proved in step 4.

**Blocked by:** step 1

### ✅ 3. ⚠ Create the production database

**Proves:** a separate Neon project holds the tables, 120 Restaurants and 3,000 Dishes.

**Files:** none

**Build:** in Neon, create a project named `twiggy-genie-prod` in AWS Europe West 2 (London), or in
Frankfurt if London is not offered. Copy its connection string with connection pooling turned **off**,
and change it in the two places `.env.example` describes. Then, in PowerShell from the repo root:

```
$env:DATABASE_URL = Read-Host "Production DATABASE_URL"
uv run --directory apps/backend alembic current
uv run --directory apps/backend alembic upgrade head
uv run --directory apps/backend python -m scripts.seed
Remove-Item Env:DATABASE_URL
```

The variable wins over `apps/backend/.env` in that window only. The last line removes it, so that later
commands go to the dev database again.

**Verify:** ⚠ **a person must** see `alembic current` name no revision, which shows that this is the new
database, and the seed script print the new project's host, 120 Restaurants and 3,000 Dishes.

**Blocked by:** none

### ✅ 4. ⚠ Create the Northflank service

**Proves:** Northflank builds the image from GitHub, and the app answers on a public URL.

**Files:** none

**Build:** push `main`. In Northflank, create a project in Europe West, and in it a **combined service**,
the kind that builds and deploys one repository:

| Setting | Value |
|---|---|
| Repository and branch | `Sarthak030506/twiggy-genie`, `main` |
| Build type | Dockerfile |
| Dockerfile location | `/apps/backend/Dockerfile` |
| Build context | `/apps/backend` |
| Port | `8000`, HTTP, public |
| Instances | 1 |
| Readiness check | HTTP, path `/health`, port `8000` |

Runtime variables, and not build arguments:

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | the changed connection string from step 3 |
| `SIMULATOR_SPEED` | `5` |

**Verify:** ⚠ **a person must** see the build pass and `https://YOUR_HOST/health` return
`{"status":"ok"}`.

**Blocked by:** steps 2 and 3

### ✅ 5. ⚠ Open `/mcp` on the live hostname

**Proves:** an MCP Client with an Eval Token can place an Order on the live link.

**Files:** none

**Build:** add this variable in Northflank, with the public hostname from step 4 and no `https://`, and
let the service restart:

```
MCP_ALLOWED_HOSTS=["YOUR_HOST", "localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*"]
```

**Verify:** ⚠ **a person must** run these README commands with `https://YOUR_HOST` in place of
`http://localhost:8000`: get an Eval Token; list the Tools with MCP Inspector and see eight; then search,
add to the Cart, preview, place, track and cancel. An answer of 421 means the hostname is wrong. An agent
can run these too, once it has the URL.

**Blocked by:** step 4

### ✅ 6. ⚠ Count Eval Tokens by the caller's own IP

**Proves:** two networks have separate limits, and a made-up header does not avoid the limit.

**Files:** none

**Build:** call `/health` and read the IP address at the start of its line in Northflank's logs. Until
this step it is the proxy's. Set `FORWARDED_ALLOW_IPS` to the private network that address is in, such as
`10.0.0.0/8`, and never to `*`. See the first two traps in `docs/design/eval-token.md`.

**Verify:** ⚠ **a person must** call `/health` from the laptop's network and from a phone's mobile data,
and see two different public addresses in the logs. Then call it with `-H "X-Forwarded-For: 1.2.3.4"` and
see the real address, not `1.2.3.4`.

**Blocked by:** step 4

### ✅ 7. Document the live link

**Proves:** a reader can reach the live link, and a push to `main` deploys by itself.

**Files**
- modify `README.md`: the live URL, a short "Deploying" section, M3's status, the AI usage log
- modify `docs/plans/eval-token.md`: tick the item that step 6 finishes

**Build:** "Deploying" gives the settings and variables from steps 4 to 6 without any secret value, the
production commands from step 3, and the order for a commit with a migration.

**Verify:** the check, and no secret in the staged diff. ⚠ **a person must** push, see Northflank start a
deploy without being asked, and see `/health` keep answering while it runs.

**Blocked by:** steps 5 and 6

### 8. ⚠ Test the live link after a night idle

**Proves:** whether the free plan sleeps.

**Files**
- modify `docs/DECISIONS.md`: move the result out of "Still open"

**Build:** leave the service alone overnight, with no open tab or MCP Client connected to it. In the
morning, before anything else touches it, run this twice:

```
curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" https://YOUR_HOST/health
```

Then list the Tools once with MCP Inspector, which also wakes Neon.

**Verify:** ⚠ **a person must** compare the two times. Close together means that it did not sleep. A
first call that is several seconds slower, or a restart in the logs at that moment, means that it did.

**Blocked by:** step 7

---

## A person must run

- [x] Create the production Neon project, then migrate and seed it: step 3.
- [x] Push `main`: after step 2.
- [x] Create the Northflank project and service: step 4.
- [x] Set `MCP_ALLOWED_HOSTS` and place an Order on the live link: step 5.
- [x] Set `FORWARDED_ALLOW_IPS` and check it from two networks: step 6.
- [ ] Push `main` and watch the automatic deploy: after step 7.
- [ ] The overnight test: step 8.
- [ ] After submitting on 27 Dec, turn off automatic builds and deploys (CI and CD) in Northflank.

## Not in this plan

- **The site on Vercel and its rewrites:** the frontend slice, which must also check that Genie's replies
  stream through them.
- **`LLM_API_KEY` and the other model variables:** the Genie slice.
- **The Trap Script:** the Guardrails slice. It can use the live link.
- **Moving to Railway:** only if step 8 shows that the service sleeps.
