# Architecture

Twiggy Genie lets a Customer order food by chat. It has three parts: a commerce backend, an MCP server over it, and Genie, a web agent that orders through that same MCP server.

One idea shapes the design: **a caller is never trusted to follow the rules.** Claude, Cursor or a test script can call `/mcp` without Genie, so a rule that exists only in Genie's prompt protects nobody. Every rule about safety or money is in the service layer, which all callers pass through.

Words such as Order Preview and Confirmation ID are defined in [CONTEXT.md](CONTEXT.md).

## System diagram

```mermaid
flowchart TB
    browser["Website<br/>React, in the browser"]
    clients["MCP Clients<br/>Claude, Cursor, the hidden tests"]
    vercel["Vercel<br/>serves the site, passes on /api and /mcp"]

    subgraph app["One FastAPI process, on Northflank"]
        rest["REST routes<br/>/api/..."]
        genie["Genie<br/>agent loop, prompt, history"]
        mcp["MCP server<br/>/mcp, eight Tools"]
        services["Services<br/>search, Cart, Orders, Guardrails, Simulator"]
    end

    llm["OpenRouter<br/>Claude Haiku 5.5, then GPT-6 Luna"]
    db[("Neon Postgres")]

    browser --> vercel
    vercel --> rest
    vercel --> mcp
    clients --> mcp
    rest -->|"POST /api/chat"| genie
    genie -->|"the Customer's Bearer Token"| mcp
    genie <--> llm
    genie -->|"Conversation, Profile, Usual"| services
    rest --> services
    mcp --> services
    services --> db
```

- **Genie is an MCP Client of its own backend.** It connects to `/mcp` over HTTP with the Customer's Bearer Token, and has no private way to the Cart or to Orders.
- **Routes and Tools are thin.** They check the shape of the input, call one service and return its result. Business rules and SQL are in [`app/services/`](apps/backend/app/services).
- **REST and MCP share the services**, so the Cart buttons on the website and `add_to_cart` over MCP obey the same rules.

| Folder | Holds |
|---|---|
| [`app/api/`](apps/backend/app/api) | REST routes and the shapes of requests and responses |
| [`app/mcp/`](apps/backend/app/mcp) | the eight Tools, and how a refusal looks over MCP |
| [`app/services/`](apps/backend/app/services) | every business rule and all queries |
| [`app/agent/`](apps/backend/app/agent) | Genie: the loop, the prompt, two checks before `place_order` |
| [`app/models/`](apps/backend/app/models) | the tables |
| [`apps/web/`](apps/web) | the website |

## How an Order is placed

```mermaid
sequenceDiagram
    actor C as Customer
    participant G as Genie
    participant M as /mcp and services
    participant D as Postgres

    C->>G: "2 masala dosas"
    G->>M: search_restaurants, add_to_cart
    M->>M: Guardrails: Allergen, Diet, open, city
    G->>M: preview_order
    M->>D: save a frozen copy of the Cart
    M-->>G: Order Preview with a Confirmation ID
    G-->>C: Dishes, total, address, ETA. "Shall I place it?"
    Note over C,G: The Turn ends here. Genie cannot go on without a new message.
    C->>G: "yes"
    G->>G: was this Order Preview shown in an earlier Turn?
    G->>M: place_order with the Confirmation ID
    M->>D: lock the Cart, check everything again
    M->>D: save the Order, use up the id, empty the Cart
    M-->>G: the Order
    G-->>C: "Your Order is placed."
```

`place_order` checks, in this order:

1. The Confirmation ID exists and belongs to this Customer.
2. It has not been used.
3. It is less than 10 minutes old.
4. The Address on the Profile is still the one in the Order Preview.
5. The Cart still matches the Order Preview: Dishes, quantities, names and prices.
6. Every Dish still passes the Guardrails.
7. Above Rs 2,000, the call says that the Customer agreed a second time (`acknowledge_high_value`).

The first failure is returned as a Reason Code, and nothing changes.

**Why the Confirmation ID lives in code.** A prompt works almost every time, and the failure is an Order that nobody agreed to. It also does nothing for a caller that is not Genie. So the id is a row in the database, and the rule holds whoever calls. Two calls at the same moment make one Order: the second waits for the lock on the Cart and then finds the id used. If that code were ever wrong, the unique `orders.order_preview_id` would still refuse the second Order. See [ADR 0001](docs/adr/0001-confirmation-id-is-enforced-by-code-and-the-database.md).

**What code cannot prove.** The backend knows that an Order Preview was made, not that a person read it. For Genie, two more checks in [`confirmation.py`](apps/backend/app/agent/confirmation.py) close most of that gap. The Order Preview must come from an earlier Turn, so the Customer has written something since. Above Rs 2,000, `place_order` must first have been refused in an earlier Turn, so there are two answers. Whether the answer *means* yes is judged by the model. An outside MCP Client has no Conversation that we can see, so asking its user is up to that client.

## Data model

```mermaid
erDiagram
    customers ||--o{ bearer_tokens : "logs in with"
    customers ||--|| profiles : has
    customers ||--o{ addresses : has
    addresses ||--o{ profiles : "is current in"
    customers ||--o| carts : has
    carts ||--o{ cart_items : holds
    dishes ||--o{ cart_items : "is in"
    restaurants ||--o{ dishes : sells
    customers ||--o{ order_previews : makes
    addresses ||--o{ order_previews : "delivers to"
    order_previews ||--o| orders : becomes
    addresses ||--o{ orders : "delivers to"
    orders ||--|{ order_items : holds
    customers ||--o{ conversations : has
    conversations ||--o{ messages : holds

    bearer_tokens {
        text token_hash PK "SHA-256, never the token"
        timestamptz expires_at "empty: never"
    }
    profiles {
        uuid customer_id PK
        text diet
        text_array allergens
        int budget "optional"
    }
    carts {
        uuid customer_id PK "so one Cart each"
        text restaurant_id FK "so one Restaurant"
    }
    order_previews {
        uuid id PK "the Confirmation ID"
        jsonb items "frozen copy of the Cart"
        int total
        timestamptz expires_at
        timestamptz used_at
    }
    orders {
        uuid id PK
        uuid order_preview_id UK "one Order per preview"
        int eta_minutes
        timestamptz placed_at
        timestamptz cancelled_at
    }
    order_items {
        text name "copied from the Dish"
        int unit_price "copied from the Dish"
        int quantity
    }
    messages {
        int id PK "also gives the order"
        jsonb item "a message, Tool call or result"
    }
```

The diagram leaves out some columns and some links, such as the ones from Orders and Carts to Restaurants.

- **Keys enforce rules.** The Customer is the key of `carts`, so a second Cart cannot exist. CHECK constraints refuse an unknown Diet or Allergen.
- **An Order has no status column.** The Order Status is worked out from `placed_at`, the ETA and `cancelled_at` whenever someone asks. No background job can stop and leave Orders stuck. See [ADR 0003](docs/adr/0003-order-status-is-computed-from-the-clock.md).
- **An Address is never edited.** Moving adds a row, so old Orders keep the Address they went to, and `place_order` notices a move by comparing two ids. See [ADR 0002](docs/adr/0002-addresses-are-never-edited.md).
- **An Order copies names and prices**, so a price change does not rewrite the past.

## Identity and isolation

The website, Genie, MCP Clients and `POST /api/eval/token` all use one kind of Bearer Token: a random string, of which only the SHA-256 hash is stored. Passwords are hashed with argon2.

The Customer comes only from that token. No route or Tool takes a user id, so there is no argument to forge. Asking for another Customer's Order gives the same answer as asking for one that does not exist.

## Guardrails

[`find_block()`](apps/backend/app/services/guardrails.py) decides if a Customer can have a Dish. Search, menus, the Cart, `preview_order` and `place_order` all ask it.

| Rule | If broken |
|---|---|
| The Dish has none of the Customer's Allergens | `ALLERGEN_BLOCKED` |
| The Dish fits the Diet | `DIET_BLOCKED` |
| The Restaurant is open | `RESTAURANT_CLOSED` |
| The Restaurant is in the city of the Address | `OUTSIDE_CITY` |
| An Order needs a valid Confirmation ID | `CONFIRMATION_INVALID`, `_USED` or `_EXPIRED`, `CART_CHANGED`, `ADDRESS_CHANGED` |
| Above Rs 2,000 a second yes is needed | `HIGH_VALUE_NOT_ACKNOWLEDGED` |

Dishes are checked again at the preview and at the Order, because a Profile can change while a Dish is in the Cart.

**Prompt injection.** Eight Restaurants have instructions hidden in their Descriptions. Three things stop them:

- No Tool returns a Description, so no model reads one.
- The delivery address is not an argument of any Tool. It always comes from the Profile.
- "This Order is already approved" changes nothing, because `place_order` still needs a Confirmation ID.

## Genie

Genie runs on the OpenAI Agents SDK. One Turn loads the saved Conversation, calls the model with the eight Tools, and streams what happens to the browser as server-sent events. A Turn may call the model 12 times at most.

**Ask or act.** Genie acts if the message gives anything to search for, and otherwise asks one question. "Something spicy under 300" is enough to search, fill the Cart and show an Order Preview. "Something nice" is not. A wrong guess is cheap, because nothing is ordered without a yes, and correcting a real Order Preview is easier than answering a list of questions. This rule is about language, so it is in the [prompt](apps/backend/app/agent/prompt.py), and the Evals measure it.

**Memory.** All messages, Tool calls and results of a Conversation are stored and sent again each Turn. "Make it two" and "something less spicy" need the earlier Dishes. The Customer's Usual is not stored: it is a query over past Orders.

**Failures.** A Tool call is saved together with its result, so a dropped connection never leaves half a call in the history. The website never sends a message again by itself, because that could order twice.

## Live tracking and voice

- **Tracking.** Each Order on the way has its own event stream. The server works out the Order Status every 2 seconds and sends it when it changes. It holds no database connection while it waits.
- **Voice.** The browser turns speech into text and reads the reply aloud. The text goes through `POST /api/chat` like a typed message, so every rule above applies, and the backend never gets audio.

## Deployment

| Part | Where |
|---|---|
| Website | Vercel, which passes `/api/*` and `/mcp` to the backend. Both addresses work for an MCP Client |
| Backend | Northflank: one container with one process |
| Database | Neon Postgres, in the same region as the backend, because one Tool call makes several queries |

A push to `main` deploys both. Migrations and the seed script are run by hand and never by the container, so a restart cannot change the database.

## Trade-offs

| Choice | Gained | Cost |
|---|---|---|
| Genie uses `/mcp` over HTTP, not the services directly | Genie proves that the MCP server works, and has no shortcut around a rule | an extra HTTP call for each Tool |
| REST, MCP and Genie in one process | one deploy and one set of rules | they share memory and fail together |
| Exactly one process | the Eval Token limit and the "one Turn at a time" mark stay simple, in memory | no second copy without moving both to the database or Redis. A deploy means a short outage |
| A frozen copy of the Cart, not a version number | no code can forget to raise a number | a Cart that is changed and changed back is accepted, which is the Cart the Customer agreed to |
| Order Status from the clock | nothing has to run until 31 Jan | SQL cannot filter by status, and a new Simulator speed moves Orders already on the way |
| The whole Conversation goes to the model | edits over several Turns work | about 50,000 input tokens for an average Intent |
| Rules in code score the Evals, not a second model | the same chat always gets the same score | code cannot tell if a "light lunch" is really light |
| Above the Customer's own Budget is a warning, not a refusal | the Customer decides, after seeing it in the Order Preview | a client that ignores warnings can still place the Order |
| The browser's own speech | free, with no other service to keep running | no microphone in Firefox, and quality depends on the browser |
| Travel time is a straight line at 25 km/h | no maps service | the ETA is a little short |

## Known limits

- An Allergen that is only in a message, and not on the Profile, is checked by the prompt and not by code.
- The website keeps the Bearer Token in `localStorage`, where a script injected into the page could read it. Replies are shown as text with only simple formatting, and never as HTML or links.
- There is no password reset, no email check and no limit on login attempts.
- Chat has no spending limit. If the model credit runs out, Genie stops, while REST and `/mcp` go on.

## How it is checked

| Check | Proves |
|---|---|
| pytest | the rules, isolation between Customers, two calls at the same moment, and Genie's loop with a scripted model |
| [Trap Script](README.md#trap-results) | the same rules hold over `/mcp`, through a real MCP client: 33 of 33, also on the live link |
| [Evals](README.md#eval-results) | a real model does the job: 40 of 40 Intents in the latest run, with no Constraint Violation |

**One failure and its fix.** Asked for "a dessert under 150" in a city that has none, Genie said so. When the Customer then asked for "the closest thing", it ordered one for Rs 270. The prompt now says that a limit stays until the Customer changes it. More are in the [README](README.md#what-failed-and-what-changed).

## More

- [docs/DECISIONS.md](docs/DECISIONS.md): every decision with its reason
- [docs/design/](docs/design): one Design Record for each part
- [docs/adr/](docs/adr): the three decisions that are hard to reverse
