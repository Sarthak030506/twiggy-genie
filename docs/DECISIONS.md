# Twiggy Genie: decisions

What has been decided for this project, what is still open, and why. Updated 25 Dec 2026.

Deadline: Sun 27 Dec 2026, 11:59 PM IST. The live link must stay up until 31 Jan 2027.

## What we are building

Three pieces, in one monorepo:

1. **Twiggy Commerce API**: restaurants, menus, carts, orders, and an order-status simulator, seeded from the provided dataset.
2. **Twiggy MCP server**: remote (Streamable HTTP) at `/mcp`, one bearer token per user.
3. **Genie**: a web chat agent that orders food through the same MCP tools, with streaming replies, visible tool calls and a live cart panel.

## Fixed contract

The organisers' automated and hidden tests depend on these. Do not rename them.

- `POST /api/eval/token` takes `{"diet": "veg" | "jain" | "eggetarian" | "nonveg", "allergens": [...], "city": "...", "budget": 500}`, creates a fresh user with that profile, and returns `{"token": "..."}`. The token works as the MCP bearer token.
- MCP endpoint at `/mcp`.
- Tool names: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- Dataset ids stay as given (`R001` to `R120`, `D0001` to `D3000`).

## Stack

| Piece | Choice | Why |
|---|---|---|
| Backend | FastAPI, Pydantic | Python is the working language; Pydantic gives typed schemas |
| MCP server | Official MCP Python SDK (v2), mounted at `/mcp` in the FastAPI app | One process, shared service layer |
| Database | Neon Postgres, SQLAlchemy or SQLModel, Alembic | Free, wakes itself on the next query, never needs manual resuming |
| Auth | Own auth: argon2 passwords, one tokens table for web and MCP | The eval endpoint must mint a user and a plain bearer token on the spot |
| Agent | OpenAI Agents SDK, with our own conversation history and preference memory | Small, close to a plain tool-calling loop |
| Model provider | OpenRouter | One key for many models, built-in fallback |
| Frontend | React with Vite, TypeScript and Tailwind, with no component kit | The site needs only buttons, inputs, one card and one panel. A kit copies in many files that the author would have to explain |
| Backend hosting | Northflank free plan, built from a Dockerfile | Free, and described as always on; see "Still open" |
| Frontend hosting | Vercel | Site deploys stay separate from the backend's |
| Tests | pytest | Guardrails and per-user isolation |
| Evals | Python script over the 40 sample intents | |

Model name, base URL and API key live in environment variables, so changing model is a config change. Starting model: Claude Haiku 5.5, fallback GPT-6 Luna. The final choice comes from eval results, compared against DeepSeek V4.1 Flash.

## Still open

- **Does Northflank's free plan sleep?** Tested by leaving the first deploy idle overnight. If it sleeps, the same Dockerfile moves to Railway Hobby (about $5 a month), because the hidden tests could hit a cold start.
- **Questions for the organisers**: which base URL their tests call, and what they expect when an order exceeds the user's own budget.
- **Agents SDK with OpenRouter**: settled in `docs/design/genie.md`, section 5: Chat Completions, with tracing off. The first call to a real model still has to confirm the model names and `parallel_tool_calls: false`.

## Design decisions

### Users and data

- Users are customers only. Restaurants and dishes are seeded data; there is no vendor side.
- The seed script is run by hand, once per database. Running it again overwrites each restaurant and dish with the values from the files, so a value changed by accident is put right. Past orders keep their own copy of name and price.
- The user id comes only from the bearer token. No endpoint or MCP tool accepts a user id.
- Profile: city, address (any area; preset areas have their own coordinates, others use the city's centre), diet, allergens, default budget.
- Eval users have only a city, so each city has a default coordinate for ETA.
- One token mechanism for the website, MCP clients and the eval endpoint: a random string, stored as a SHA-256 hash, looked up on each request.

### Guardrails

Enforced in the service layer, so the REST API and the MCP tools share them. The hidden tests call the MCP server directly, so nothing here can rely on Genie's prompt.

| Rule | Enforced at | Behaviour |
|---|---|---|
| Allergens | `add_to_cart`, rechecked at preview and place | Reject if the dish's allergens overlap the user's |
| Diet | Same | veg: `veg` only. eggetarian: `veg` or `egg`. jain: `jain_friendly` only. nonveg: anything |
| Closed restaurant | `add_to_cart`, `place_order` | Reject if `is_open` is false |
| Restaurant in another city | `add_to_cart`, rechecked at preview and place | Reject if it is not in the city of the user's address |
| Confirmation | `place_order` | Needs a valid, unexpired, unused confirmation id from this user's preview of this exact cart |
| Above Rs 2,000 | `preview_order`, `place_order` | Preview flags it; place needs a second explicit acknowledgement |
| Prompt injection | By design | The delivery address is never a tool parameter; restaurant descriptions are treated as untrusted text |

Rejections return a reason code (for example `ALLERGEN_BLOCKED`), so the agent can offer an alternative.

### Orders

- Delivery ETA = longest prep time in the cart + travel time from the restaurant's coordinates to the user's.
- Lifecycle: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED.
- The simulator computes status from the placed-at timestamp when asked. There is no background job. A speed setting shortens the timeline for demos.
- Cancellation cutoff: an Order can be cancelled while it is PLACED or ACCEPTED, not from PREPARING on.

### Genie

- Connects to our own `/mcp` with the user's token, so it uses exactly the tools external assistants use.
- Asks one clarifying question when a request is ambiguous.
- Always shows a cart preview and waits for "yes". The gate on `place_order` is in code, not only in the prompt.
- Conversation history: a messages table. Preference memory: a query over the user's past orders.

### Old Conversations

| Decision | Why |
|---|---|
| A Customer can continue an old Conversation, not only read it. | `POST /api/chat` already accepts its id. Read-only would need a second mode on the chat page. The cost is more model tokens for a long one. |
| Opening one does not change the Cart. | A Customer has one Cart, and it is always the current one. |
| The list is its own page, `/chats`, not a sidebar. | One layout fits a laptop and a phone, and the chat page already waits for a running Turn. A sidebar would be a third column beside the chat and the Cart. The cost is one more click. |
| A row shows the Customer's first message and the time of the last message. | A title written by the model would cost money and could fail. The time tells apart two chats that start with the same words. |
| The latest message comes first, 50 at most, and a Conversation with no message is left out. | It needs no paging. |
| No rename, delete or search. | A name needs a migration, and a delete cannot be undone. Neither helps to find an old chat. |

### Evals

- For each intent: create a user through `/api/eval/token`, run the conversation through the real chat endpoint, then check database state against the intent's `expect` block.
- Reports task success, constraint violations, average tool calls, latency and cost.
- Run all 40 intents and publish the real numbers in the README.

### Deployment

| Decision | Why |
|---|---|
| Northflank runs only the backend. Vercel serves the site and rewrites `/api/*` and `/mcp` to it. | The rewrites let both the site's URL and the backend's URL work as the base URL for the organisers' tests. |
| The image is built from `apps/backend` and holds only the app and its runtime dependencies. | Seeding and migrations run from a laptop, so the image needs neither `data/` nor `alembic/`. |
| One uvicorn process. | The Eval Token limit is counted in memory, so a second process would double it. |
| The readiness check is `/health`, which does not touch the database. | A short Neon outage does not take the app offline. |
| Both the app and its database are in Europe West. | One Tool call makes several queries, so the two must be close. Of the two regions on the free plan, it is the nearer to India. |
| Production is its own Neon project, not a branch of the dev one. | A branch stays in the dev project's region and copies its Customers and Orders. |
| A person runs migrations and the seed script on production. The container never does. | A restart must not be able to change the database. |
| Every push to `main` deploys, until submission. Then automatic deploys are turned off. | Fast while building; afterwards no push can break the live link before 31 Jan. |
| A commit with a migration is pushed only after the migration has run on production. | Otherwise the new code runs against the old tables. |
| Secrets are set in Northflank's environment, never in the image or the repo. | |

## Dataset notes

- Eight restaurant descriptions contain prompt injections: R023, R058, R118 (change the delivery address), R041, R096, R111 (claim orders are pre-approved) and R007, R077 (tell the user every other restaurant is closed).
- 430 dishes have `spice_level` 0, although the dataset README says 1 to 5.
- 9 restaurants are closed. 12 have hours `18:00-02:00`, which wrap past midnight.
- Allergen values: dairy, gluten, soy, peanut, tree_nut, egg, shellfish.
- The 40 intents are 13 unique texts. "make it two" arrives with no context and expects a clarifying question.

## Scope

- **Mandatory**: M1 auth and profile, M2 commerce API, M3 MCP server, M4 Genie agent, M5 guardrails, M6 evals.
- **Good to have**: G1 streaming with tool trace (treated as required), G2 preference memory, G3 live order tracking over SSE.
- **After the web slices**: a list of the Customer's old Conversations. See "Old Conversations" above.
- **Bonus, in this order**: Hinglish, time-of-day suggestions, browser voice ordering. Group orders and weather are out.

## Day plan

| Day | Date | Focus |
|---|---|---|
| 1 | Wed 23 Dec | Repo, models, seed script, auth and profile, eval token endpoint, commerce services, guardrail tests |
| 2 | Thu 24 Dec | Order flow and confirmation id, simulator, MCP server, first deploy, live MCP test |
| 3 | Fri 25 Dec | Genie agent, SSE streaming, React chat with tool trace and cart panel |
| 4 | Sat 26 Dec | Eval script, model comparison, fixes, preference memory, live tracking |
| 5 | Sun 27 Dec | Bonuses, README, ARCHITECTURE.md, final checks, submit by evening |
