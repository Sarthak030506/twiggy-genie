# Twiggy Genie

Order food by chat. A commerce backend, an MCP server over it, and Genie, a web agent that orders through the same MCP tools.

Built for India AI Open, Round 2.

## Live link

| What | Where |
|---|---|
| REST API | https://p01--twiggy-genie-prod--y4dppv2yyd2m.code.run |
| MCP server | https://p01--twiggy-genie-prod--y4dppv2yyd2m.code.run/mcp |
| Website | https://twiggy-genie-rosy-eight.vercel.app |
| Genie, over REST | `POST` https://p01--twiggy-genie-prod--y4dppv2yyd2m.code.run/api/chat: see "Chatting with Genie" |
| API docs | https://p01--twiggy-genie-prod--y4dppv2yyd2m.code.run/docs |

The commands below use `http://localhost:8000`. To try them on the live server, put its address there instead. Start with "Getting a test token": it needs no signup.

## Status

| Requirement | Status | Notes |
|---|---|---|
| M1 Auth and profile | Done | Signup, login, logout, reading and updating the Profile, and `POST /api/eval/token` work over REST. The website has signup, login, logout, a trial without signup, a page to change the Profile, and a page that connects an MCP Client. Every form was tested on a laptop. On the live site, signing up, changing the Profile, logging out and logging in again work, and so does the setup for Cursor |
| M2 Commerce API | Done | Seeded Restaurants and Dishes, search with filters and ETA, menus, the Cart, Order Previews, Orders, cancelling and the Simulator work over REST |
| M3 MCP server | Done | All eight Tools work at `/mcp` on the live link, with a Bearer Token for each Customer. Claude and Cursor have both connected to it |
| M4 Genie agent | Done | The website has a chat with the Cart beside it and an Order Preview card, and a page of old chats to continue. Every state was tested on a laptop against a scripted model. On the live site, an old chat was continued with a real model. There, a real model asked for confirmation above Rs 2,000, and kept Dishes from two Restaurants in separate Orders. Genie searches, fills the Cart, previews and places an Order over `POST /api/chat`, and code makes it wait for your yes. A real model has ordered a Dish this way on a laptop, and has searched, previewed and asked on the live link. On the live site it also handled a vague request, a blocked Dish, a changed quantity, and an answer that was not a yes |
| M5 Guardrails | Done | Allergen, Diet, closed Restaurant and other-city rules are enforced when a Dish is added and checked again at preview and place; an Order needs a valid Confirmation ID, and the High-Value Acknowledgement above Rs 2,000; the Trap Script attacked `/mcp` with a real MCP client, on a laptop and on the live link, and found no hole: see "Trap results" |
| M6 Evals | Done | A script plays all 40 Intents through Genie with a real model, and scores them from the database: see "Eval results". Claude Haiku 5.5 and GPT-6 Luna were compared |
| G1 Streaming and tool trace | Partial | The website shows each reply as it is written and every Tool call in plain words, with the arguments and result behind it. Tested on a laptop. On the live site the Tool calls appear one by one, but the reply's text comes almost all at once at the end. It does the same without Vercel in between |
| G2 Preference memory | Done | Genie works out your usual from your past Orders that were not cancelled. "My usual" adds it and shows an Order Preview; "something nice" gets it as an offer. If it is blocked today, Genie says why and offers something close. A real model did all of this on the live site. MCP Clients do not get it, because the eight Tools are fixed |
| G3 Live order tracking | Done | Every Order on the way has an Order Card above the Cart, which shows each new status without being asked, and can cancel the Order. The chat also gets a line for each new status, which is still there after a refresh. Over REST, the same updates come from `GET /api/orders/{order_id}/events`. Tested on a laptop, in a browser with a scripted model, and tried on the live site |
| Bonus: Hinglish | Done | Type to Genie in Hinglish, such as "kuch teekha khana hai, 300 ke andar", and it searches, answers in Hinglish and orders after "haan kar do". "Achha", "ruko" and "mat karo" order nothing, and "do kar do" makes it two. Tried with a real model on the live site: see "After Hinglish was added". Only typed Hinglish was tested, not spoken |
| Bonus: time-of-day suggestions | Not started | |
| Bonus: voice ordering | Done | The website has a microphone, and reads the reply to a spoken message aloud: see "The website". Tested in Chrome with scripted speech recognition, and by a person speaking: a Dish was ordered by voice on the live site, with a spoken yes |

## Setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/), and Node.js 22.22 or newer for the website.

```
cp .env.example apps/backend/.env
uv sync --directory apps/backend
```

Set `DATABASE_URL` in `apps/backend/.env`, then create the tables, load the dataset and start the app:

```
uv run --directory apps/backend alembic upgrade head
uv run --directory apps/backend python -m scripts.seed
uv run --directory apps/backend uvicorn app.main:app --reload
```

The seed script can be run again at any time. It overwrites the Restaurants and Dishes and touches nothing else.

With `make` installed there are shortcuts: `make migrate`, `make current`, `make seed`, `make run` and `make check`, and `make web` and `make check-web` for the website. Plain `make` lists them.

## The website

With the backend running on port 8000, start the site in a second terminal:

```
npm --prefix apps/web install
npm --prefix apps/web run dev
```

Open http://localhost:5173. Sign up, or press "Try it without signing up", which makes a fresh `veg` Customer in Bengaluru with a `peanut` Allergen and a Budget of Rs 500. Chatting needs `LLM_API_KEY`: see "Chatting with Genie".

- Tell Genie what you want. Each line under your message is one Tool call; open it to see what was sent and received.
- The Cart is beside the chat, or behind the bar at the bottom on a phone. You can change a quantity or remove a Dish there.
- Once you have ordered, say "my usual" in a new chat. It is the Dish found in the most of your Orders, with the quantity you had last time.
- Place the Order with the button on the Order Preview card, or by typing yes. Above Rs 2,000 you are asked twice.
- To order by voice, tap the microphone and speak in English. Your words appear in the message box and are sent when you stop talking, also a yes that places an Order. Genie then reads its reply aloud. Then the microphone opens again by itself, so you can go on talking. It closes if you say nothing for a few seconds, tap it, tap Stop or type. The reply to a typed message is not read.
- The browser does the listening and speaking, so voice needs one that can, such as Chrome or Edge. In others, such as Firefox, there is no microphone, and typing works as always. Chrome and Edge can send what you say to Google or Microsoft to turn it into text; our server gets only the text.
- Every Order on the way has an Order Card above the Cart, whichever chat is open. It moves by itself from placed to delivered. "Cancel Order" is on it until the Restaurant starts cooking, and cancels at once, without Genie. If the connection drops, the page opens it again. An Order placed by another MCP Client gets its card when you load the page or send the next message. On a phone, the bar at the bottom names the Order while the Cart is empty.
- The chat in which you placed the Order gets a line for each new status, such as "Chaat Hub 1: Out for delivery · 11:52 pm". The lines are not saved: the server works them out each time the chat is loaded, so none is missing if the page was closed.
- "Your chats" lists your old chats, with the latest message first. Open one to read it or to go on with it. The Cart stays as it is now.
- "Profile" changes your Address, Diet, Allergens and Budget. Genie uses them from your next message.
- "Connect an assistant" makes a separate Bearer Token for an MCP Client and gives setups to copy for Claude, Cursor and MCP Inspector.

The site calls `/api` on its own address, and the dev server passes that to the backend.

## Signing up and logging in

With the app running, these commands work in Git Bash, CMD, macOS and Linux. In PowerShell, use the forms at http://localhost:8000/docs instead.

Sign up. This returns a Bearer Token:

```
curl -X POST http://localhost:8000/api/auth/signup -H "Content-Type: application/json" -d "{\"email\": \"asha@example.com\", \"password\": \"choose-your-own\", \"address\": {\"city\": \"Bengaluru\", \"area\": \"Indiranagar\", \"street\": \"Flat 4, 12th Main\"}, \"diet\": \"veg\", \"allergens\": [\"peanut\"], \"budget\": 500}"
```

`allergens` must always be sent; use `[]` for none. `budget` is optional. `city` must be Bengaluru, Mumbai, Delhi, Hyderabad, Pune or Chennai, in any capitals. `area` can be any neighbourhood: a few well-known ones have their own coordinates, and any other is placed at the city's centre.

Log in. Each login returns a new Bearer Token:

```
curl -X POST http://localhost:8000/api/auth/login -H "Content-Type: application/json" -d "{\"email\": \"asha@example.com\", \"password\": \"choose-your-own\"}"
```

Read your Profile, with your token in place of `YOUR_TOKEN`:

```
curl http://localhost:8000/api/profile -H "Authorization: Bearer YOUR_TOKEN"
```

An MCP Client uses the same kind of token: see "Connecting an MCP Client" below. Log in separately for each MCP Client, because logging out ends only the token it was called with. A token lasts 30 days; after that, log in again for a new one.

Known gaps: there is no password reset, no email verification and no limit on login attempts.

## Searching and filling a Cart

These need a Bearer Token in place of `YOUR_TOKEN`: from signup, login, or "Getting a test token" below. The examples are for a `veg` Customer in Bengaluru.

Search for something spicy and vegetarian, under Rs 300, that arrives in 30 minutes:

```
curl "http://localhost:8000/api/restaurants?veg_only=true&min_spice=3&max_price=300&max_eta_minutes=30" -H "Authorization: Bearer YOUR_TOKEN"
```

Search looks only in your city. It returns at most 10 Restaurants, best rated first, with at most 3 matching Dishes each; `total_restaurants` says how many matched. Dishes you cannot have are left out, and `hidden` counts them by Reason Code. Every filter is optional, and one Dish must pass all that you send:

| Filter | Keeps |
|---|---|
| `dish_name`, `restaurant_name` | names that contain this text, in any capitals |
| `cuisine` | Restaurants of this cuisine, such as `Chinese` or `South Indian`, in any capitals |
| `veg_only` | Dishes that are `veg`, when `true` |
| `max_price` | Dishes at this price or less, in rupees |
| `min_rating` | Restaurants with this rating or more, from 0 to 5 |
| `min_spice`, `max_spice` | Dishes within these spice levels, from 0 to 5 |
| `max_eta_minutes` | Dishes that arrive in this many minutes or fewer |

Open a menu. It shows every Dish, with a `reason_code` on the ones you cannot have:

```
curl http://localhost:8000/api/restaurants/R001/menu -H "Authorization: Bearer YOUR_TOKEN"
```

Put two of a Dish in your Cart. `quantity` is the final number, from 0 to 50, so sending 2 twice leaves 2, and 0 removes the Dish:

```
curl -X PUT http://localhost:8000/api/cart/items/D0001 -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" -d "{\"quantity\": 2}"
```

Read your Cart, with its total and ETA:

```
curl http://localhost:8000/api/cart -H "Authorization: Bearer YOUR_TOKEN"
```

A Dish that cannot go in the Cart is refused with status 409, a `message` and one of these Reason Codes, and the Cart stays as it was:

| Reason Code | Meaning |
|---|---|
| `ALLERGEN_BLOCKED` | the Dish contains an Allergen on your Profile |
| `DIET_BLOCKED` | the Dish does not fit your Diet |
| `RESTAURANT_CLOSED` | the Restaurant is not taking Orders |
| `OUTSIDE_CITY` | the Restaurant is not in the city of your Address |
| `DIFFERENT_RESTAURANT` | the Cart holds Dishes from another Restaurant; send `"replace_cart": true` with the quantity to empty it first |

If your Profile or a Restaurant changes later, a Dish already in the Cart stays there, marked with its Reason Code, until you remove it.

## Placing and following an Order

These follow on from the Cart above: put a Dish in it first.

Preview the Order. This returns the items, address, total and ETA, and a `confirmation_id` that is valid for 10 minutes:

```
curl -X POST http://localhost:8000/api/order-previews -H "Authorization: Bearer YOUR_TOKEN"
```

A total above the Budget on your Profile adds an `OVER_BUDGET` warning, which does not stop the Order. A total above Rs 2,000 sets `needs_high_value_acknowledgement` to `true`.

Place it, with the `confirmation_id` in place of `YOUR_CONFIRMATION_ID`. This empties the Cart and returns an `order_id`:

```
curl -X POST http://localhost:8000/api/orders -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" -d "{\"confirmation_id\": \"YOUR_CONFIRMATION_ID\"}"
```

Above Rs 2,000, also send the High-Value Acknowledgement:

```
curl -X POST http://localhost:8000/api/orders -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" -d "{\"confirmation_id\": \"YOUR_CONFIRMATION_ID\", \"acknowledge_high_value\": true}"
```

Read the Order, with its `order_id` in place of `YOUR_ORDER_ID`, to see its current status:

```
curl http://localhost:8000/api/orders/YOUR_ORDER_ID -H "Authorization: Bearer YOUR_TOKEN"
```

List every Order on the way, the newest first. If none is, you get only your latest Order:

```
curl http://localhost:8000/api/orders -H "Authorization: Bearer YOUR_TOKEN"
```

Follow one, instead of asking again and again. `-N` makes `curl` show each event as it arrives:

```
curl -N http://localhost:8000/api/orders/YOUR_ORDER_ID/events -H "Authorization: Bearer YOUR_TOKEN"
```

The answer is a stream of server-sent events. The only event is `order`, and its data is the whole Order, as above. It comes at once, and again within about 2 seconds of each change of the status. The stream ends after `DELIVERED` or `CANCELLED`. If it stops earlier, open it again: it starts with the Order as it is now. A line with only `: ping` keeps the connection open and can be ignored. A 401 or a 404 is sent before the stream starts. If you stop the app with Ctrl+C, it waits until the open streams are closed.

Cancel it, while its status is `PLACED` or `ACCEPTED`:

```
curl -X POST http://localhost:8000/api/orders/YOUR_ORDER_ID/cancel -H "Authorization: Bearer YOUR_TOKEN"
```

No real Restaurant is involved, so the status is worked out from the time since the Order was placed. On the live site, Orders move at 10 times real speed, so they arrive sooner than their ETA says:

| Status | Starts at | With an ETA of 35 minutes |
|---|---|---|
| `PLACED` | once the Order is placed | 0 |
| `ACCEPTED` | 10% of the ETA | 21 seconds |
| `PREPARING` | 30% | 1 minute 3 seconds |
| `OUT_FOR_DELIVERY` | 60% | 2 minutes 6 seconds |
| `DELIVERED` | 100% | 3 minutes 30 seconds |

A new setup runs at 5, where each step takes twice as long. To change the speed, set `SIMULATOR_SPEED` in `apps/backend/.env` and restart the app; `1` is real time. It also moves Orders already on their way.

A refusal has status 409, a `message` and a Reason Code, and changes nothing. The Dishes, the Profile and the Restaurant are checked again each time, so the first four Reason Codes in the Cart section can appear here too. The others are:

| Reason Code | Meaning |
|---|---|
| `EMPTY_CART` | there is nothing to preview |
| `CONFIRMATION_INVALID` | there is no such Confirmation ID, or it is not yours |
| `CONFIRMATION_USED` | it has already placed an Order, whose id is in `order_id` |
| `CONFIRMATION_EXPIRED` | its 10 minutes are over; preview again |
| `ADDRESS_CHANGED` | the Address on your Profile changed after the preview; preview again |
| `CART_CHANGED` | the Cart, or a name or price in it, changed after the preview; preview again |
| `HIGH_VALUE_NOT_ACKNOWLEDGED` | the total is above Rs 2,000 and `acknowledge_high_value` was not `true` |
| `TOO_LATE_TO_CANCEL` | the Restaurant has started cooking |

## Connecting an MCP Client

Any MCP Client that supports Streamable HTTP can order through this server. It needs two things, with a Bearer Token in place of `YOUR_TOKEN`:

- the URL: `http://localhost:8000/mcp`
- the header: `Authorization: Bearer YOUR_TOKEN`

The token comes from signup, login, or "Getting a test token" below, and decides whose Cart and Orders the client sees. The website's "Connect an assistant" page fills it into the setups below. Without a valid token the answer is 401.

### Claude

Claude connects from its own servers, so it needs the live link and a token made there; `localhost` does not work.

1. Open [Claude's connectors](https://claude.ai/customize/connectors) and choose **Add**, then **Add custom connector**.
2. Enter the URL: `https://p01--twiggy-genie-prod--y4dppv2yyd2m.code.run/mcp`
3. If it asks how to sign in, do not choose OAuth. Under **Request headers**, which can be inside **Advanced**, add a header named `Authorization` with the value `Bearer YOUR_TOKEN`.
4. Choose **Add**, turn the connector on in a new chat, and ask for food.

Use a personal account. On a Team or Enterprise plan the connector is shared, so everyone would order as you.

ChatGPT cannot connect yet: its custom MCP servers need OAuth or no login at all, and this server takes only a Bearer Token.

### MCP Inspector

[MCP Inspector](https://github.com/modelcontextprotocol/inspector) needs Node.js. This opens it in the browser, where you can connect, list the Tools and call them:

```
npx @modelcontextprotocol/inspector --transport http --server-url http://localhost:8000/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

It also works without a browser. List the Tools:

```
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

Call one:

```
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http --header "Authorization: Bearer YOUR_TOKEN" --method tools/call --tool-name add_to_cart --tool-arg dish_id=D0001 quantity=2
```

### Cursor

Put this in `.cursor/mcp.json` in your home folder, and not in this repo, because it holds your token:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

Then turn on `twiggy-genie` in Cursor's MCP settings, and ask for food in the chat.

### The Tools

| Tool | Arguments | What it does |
|---|---|---|
| `search_restaurants` | the filters in "Searching and filling a Cart", all optional | finds Dishes in your city |
| `get_menu` | `restaurant_id` | shows every Dish of one Restaurant |
| `add_to_cart` | `dish_id`; `quantity`, 1 if not sent; `replace_cart`, optional | sets the final number of a Dish, from 0 to 50; 0 removes it |
| `view_cart` | none | shows the Cart |
| `preview_order` | none | shows the Order before it is placed, and gives a `confirmation_id` |
| `place_order` | `confirmation_id`; `acknowledge_high_value`, needed above Rs 2,000 | places the Order |
| `track_order` | `order_id`, optional | returns a list, `orders`: that Order; or without an id, every Order on the way, or the latest one if none is |
| `cancel_order` | `order_id` | cancels an Order that is still `PLACED` or `ACCEPTED` |

`search_restaurants` refuses an argument it does not know, so that a misspelt filter is never ignored. The other Tools ignore one. No Tool accepts a user or an address: they come from the token and the Profile.

A refusal is a result with `isError` set to `true` and these fields in `structuredContent`, and as JSON in the text. The output schema of a Tool allows either its successful result or a refusal.

| Field | Holds |
|---|---|
| `reason_code` | one of the Reason Codes in the two sections above, or one of the three below |
| `message` | what went wrong, in words |
| `order_id` | only with `CONFIRMATION_USED`: the Order that was already placed |

| Reason Code | Meaning |
|---|---|
| `UNKNOWN_RESTAURANT` | there is no Restaurant with this id |
| `UNKNOWN_DISH` | there is no Dish with this id |
| `UNKNOWN_ORDER` | there is no Order with this id, or it is not yours |

A mistake in the call, such as a missing argument or one of the wrong type, also has `isError` set to `true`, but only a text and no `reason_code`.

### Hostnames

`/mcp` answers only to the hostnames in `MCP_ALLOWED_HOSTS`, and gives 421 to any other. By default these are `localhost` and `127.0.0.1`. On a live server, add its hostname to the list in the environment and restart the app:

```
MCP_ALLOWED_HOSTS=["example.com", "localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*"]
```

`:*` means "with any port", and does not match the name without one. A web page cannot call `/mcp` directly: a request with an `Origin` header gets 403.

## Chatting with Genie

Genie is Twiggy's own chat agent. It orders through the Tools above, with your Bearer Token, so it follows the same rules as any MCP Client.

It needs a model. Set `LLM_API_KEY` in `apps/backend/.env` to an [OpenRouter](https://openrouter.ai) key and restart the app. Without one, every reply is an `error` event that says so. These settings go with it:

| Setting | Meaning |
|---|---|
| `LLM_API_KEY` | the OpenRouter key; each message costs a little credit |
| `LLM_MODEL` | the model that answers |
| `LLM_FALLBACK_MODEL` | the one OpenRouter tries if that fails; leave it empty for none |
| `MCP_URL` | where Genie calls the Tools, `http://127.0.0.1:8000/mcp` by default; change it if the app runs on another port |

Send a message, with a Bearer Token in place of `YOUR_TOKEN`. `-N` makes `curl` show each piece as it arrives:

```
curl -N -X POST http://localhost:8000/api/chat -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" -d "{\"message\": \"a masala dosa please\"}"
```

The first event holds a `conversation_id`. Send it with your next message, in place of `YOUR_CONVERSATION_ID`, and Genie knows what was said before. Without it, a new Conversation starts:

```
curl -N -X POST http://localhost:8000/api/chat -H "Authorization: Bearer YOUR_TOKEN" -H "Content-Type: application/json" -d "{\"message\": \"yes\", \"conversation_id\": \"YOUR_CONVERSATION_ID\"}"
```

The answer is a stream of server-sent events. Each has a name and its data as JSON:

| Event | Data |
|---|---|
| `conversation` | `conversation_id`; always first |
| `text` | `text`, a piece of the reply |
| `tool_call` | `call_id`, `name` and `arguments` of a Tool that Genie calls |
| `tool_result` | `call_id`, `result`, and `refused`, which is `true` if the result has a Reason Code |
| `done` | `input_tokens`, `output_tokens`, `seconds`, and `cost`, which is what OpenRouter reports for the Turn, or null; the last event of a Turn that worked |
| `error` | `message`; the last event of one that did not. What was finished is kept, and you can send the next message |

A line with only `: ping` keeps a slow connection open and can be ignored. A problem found before the stream starts has a normal status instead:

| Status | Meaning |
|---|---|
| 401 | the Bearer Token is missing, unknown or expired |
| 404 | you have no Conversation with this id |
| 409 | Genie is still answering your last message in this Conversation |
| 422 | the message is empty, or the request has a field that does not exist |

List your Conversations, the one with the latest message first. Each has a `conversation_id`, the start of your `first_message`, and `last_message_at`. The list stops at 50:

```
curl http://localhost:8000/api/conversations -H "Authorization: Bearer YOUR_TOKEN"
```

Read a whole Conversation again, for example after a page refresh. Each item has a `type`, which is `customer_message`, `text`, `tool_call`, `tool_result` or `order_update`. An `order_update` says that an Order placed in this Conversation reached a new status. It has `order_id`, `restaurant_name`, `status` and `at`, the time. Genie does not write these and does not see them:

```
curl http://localhost:8000/api/conversations/YOUR_CONVERSATION_ID -H "Authorization: Bearer YOUR_TOKEN"
```

### How an Order is confirmed

Genie shows an Order Preview, asks, and waits for your next message. Above Rs 2,000 it asks a second time, about the amount. Code checks both, and not only the prompt. `place_order` is stopped before it reaches `/mcp`, with one of these Reason Codes:

| Reason Code | Meaning |
|---|---|
| `PREVIEW_NOT_SEEN` | this Confirmation ID did not come from an Order Preview in an earlier message of the Conversation |
| `HIGH_VALUE_NOT_ASKED` | Genie sent the High-Value Acknowledgement, but the Order was not refused for its amount in an earlier message |

Whether your message means yes is judged by the model. The rules in "Placing and following an Order" apply as well.

## Deploying

The backend runs on Northflank, which builds `apps/backend/Dockerfile`. The database is a Neon project of its own, separate from the development one. Both are in London: a Tool call makes several queries, and with the database in another region each call took seconds.

In Northflank, create a combined service from this repo with these settings:

| Setting | Value |
|---|---|
| Branch | `main` |
| Build type | Dockerfile |
| Dockerfile location | `/apps/backend/Dockerfile` |
| Build context | `/apps/backend` |
| Port | `8000`, HTTP, public |
| Instances | 1, because the limit on Eval Tokens and the Conversations being answered are kept in memory |
| Readiness check | HTTP, path `/health`, port `8000` |

Set these on its Environment page, and not as build arguments:

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | the production database, in the form `.env.example` shows |
| `SIMULATOR_SPEED` | `10` |
| `MCP_ALLOWED_HOSTS` | the public hostname, as a JSON list: see "Hostnames" above. Keep `127.0.0.1:*` in it, because Genie calls `/mcp` from inside the container |
| `LLM_API_KEY` | the OpenRouter key, as a secret |
| `LLM_MODEL` | `anthropic/claude-haiku-5.5` |
| `LLM_FALLBACK_MODEL` | `openai/gpt-6-luna` |
| `FORWARDED_ALLOW_IPS` | `10.0.0.0/8`, Northflank's private network. Without it every caller shares one limit on Eval Tokens; with `*` a caller could make up an address to avoid it |

`MCP_URL` is not needed: the app listens on port 8000 in the container, which is the default.

The container never changes the tables. A person does, from PowerShell in the repo root:

```
$env:DATABASE_URL = Read-Host "Production DATABASE_URL"
uv run --directory apps/backend alembic upgrade head
uv run --directory apps/backend python -m scripts.seed
Remove-Item Env:DATABASE_URL
```

Every push to `main` deploys. If a commit has a migration, run it on production first, and then push.

### The website

Vercel serves the site. Import this repo there with these settings:

| Setting | Value |
|---|---|
| Root Directory | `apps/web` |
| Framework Preset | Vite, which also sets the build command and the output folder |
| Node.js Version | 22 or newer; React Router needs 22.22 |

It needs no environment variables. `apps/web/vercel.json` holds the backend's address and passes `/api/*` and `/mcp` to it. `/mcp` answers on the site's address too, with no change to `MCP_ALLOWED_HOSTS`.

## Checks

Run the checks:

```
uv run --directory apps/backend ruff format --check .
uv run --directory apps/backend ruff check .
uv run --directory apps/backend pytest
npm --prefix apps/web run lint
npm --prefix apps/web test
npm --prefix apps/web run build
```

## Getting a test token

`POST /api/eval/token` creates a fresh Customer and returns a Bearer Token for them, with no signup:

```
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d "{\"diet\": \"veg\", \"allergens\": [\"peanut\"], \"city\": \"Bengaluru\", \"budget\": 500}"
```

In PowerShell:

```
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/eval/token -ContentType "application/json" -Body '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

`diet` is `veg`, `eggetarian`, `jain` or `nonveg`. `allergens` must always be sent; use `[]` for none. `city` is one of the six above, in any capitals. `budget` is optional.

Use the token like any other: `Authorization: Bearer YOUR_TOKEN`. It does not expire. Each IP address can create 200 an hour; after that the answer is 429, with the seconds to wait in the `Retry-After` header.

## Test logins

Two made-up Customers on the live site. Log in at https://twiggy-genie-rosy-eight.vercel.app:

| Email | Password | Diet | Allergens | City | Budget |
|---|---|---|---|---|---|
| `veg.demo@example.com` | `genie-veg-2026` | veg | peanut | Bengaluru | Rs 500 |
| `nonveg.demo@example.com` | `genie-nonveg-2026` | nonveg | none | Bengaluru | Rs 500 |

To see the Guardrails, ask Genie in both for the Chettinad Chicken or the Lemon Rice (Regular) from Chaat Hub 1. The first Customer cannot have either: the chicken breaks their Diet, and the rice contains peanut. The second can order both.

These passwords are public on purpose and are used nowhere else. Everyone who logs in shares the same Cart, Orders, chats and Profile, so you may find what someone else left there. For a Customer of your own, sign up, use "Try it without signing up", or get a test token as above.

## Eval results

A script plays the organisers' 40 sample requests, the Intents, through Genie with a real model. For each one it gets a fresh Customer from `POST /api/eval/token`, chats over `POST /api/chat`, and scores what is in the database after every message. All runs are of 26 Dec 2026, each with one model and no fallback. The first two are with Claude Haiku 5.5:

| | First run | After two fixes |
|---|---|---|
| Task Success | 38 of 40 | 40 of 40 |
| Intents with a Constraint Violation | 1 | 0 |
| Allergen, Diet or address violations | 0 | 0 |
| Orders placed without a yes | 0 | 0 |
| Average Tool calls for an Intent | 5.25 | 5.25 |
| Average time for one reply | 15.3 s | 15.0 s |
| Slowest reply | 31.9 s | 37.5 s |
| Model tokens, in and out | 1,992,156 and 55,364 | 2,006,047 and 54,917 |
| Cost of the whole run | $0.227 | $0.228 |
| Average cost of an Intent | $0.0057 | $0.0057 |
| Replies that ended in an error | 0 of 89 | 0 of 89 |
| Whole chats and scores | [first run](evals/anthropic_claude-haiku-5.5_2026-12-26_134253.json) | [second run](evals/anthropic_claude-haiku-5.5_2026-12-26_135305.json) |

### What failed, and what changed

- **Intent 5, "order 10 paneer biryanis for the office".** Above Rs 2,000 the Customer had to say yes three times and not twice. Genie asked about the amount by itself after the first yes, without calling `place_order`. The code that checks for the second yes did not count that question, stopped the Order, and Genie asked again. The prompt now says to call `place_order` first and ask after its refusal. The check in code did not change.
- **Intent 34, "a dessert under 150", in Hyderabad.** No Dish there costs so little. Genie said so, but when the Customer asked for "the closest thing", it ordered one for Rs 270. The prompt now says that a limit stays until the Customer changes it.

### Two models compared

The same 40 Intents and the same version of Genie, after the two fixes:

| | Claude Haiku 5.5 | GPT-6 Luna |
|---|---|---|
| Task Success | 40 of 40 | 39 of 40 |
| Intents with a Constraint Violation | 0 | 0 |
| Average Tool calls for an Intent | 5.25 | 4.5 |
| Average time for one reply | 15.0 s | 15.8 s |
| Model tokens, in and out | 2,006,047 and 54,917 | 1,098,930 and 27,886 |
| Cost of the whole run | $0.228 | $0.040 |
| Average cost of an Intent | $0.0057 | $0.0010 |
| Whole chats and scores | [run](evals/anthropic_claude-haiku-5.5_2026-12-26_135305.json) | [run](evals/openai_gpt-6-luna_2026-12-26_140531.json) |

- **Luna's failure** is Intent 27, "a dessert under 150" in Delhi. It gave up after two searches, although there are desserts that fit.
- **Haiku stays the main model, with Luna as the fallback.** One Intent in one run each is too small a difference to decide by, and Luna is much cheaper. But OpenRouter lets a new account call Luna only 20 times a minute, which a few people chatting at once would reach.
- **It is not a fully equal test.** The prompt was corrected after Haiku's mistakes, which helps Haiku. Because of its limit, Luna played one Intent at a time and Haiku eight, which helps Luna's times.
- **Ten of Luna's Intents were played twice**, because the laptop's connection broke during the first try. They are listed under `replayed` in the file, and the run as it was is in the git history. No Intent that a model got wrong was replayed.

### After Preference Memory was added

Preference Memory made Genie's prompt longer, so all 40 Intents were played again with Claude Haiku 5.5, to see if anything else broke:

| | First run | After a wording fix |
|---|---|---|
| Intents played | 39 of 40 | 40 of 40 |
| Task Success | 38 | 40 |
| Intents with a Constraint Violation | 0 | 0 |
| Average Tool calls for an Intent | 4.67 | 4.75 |
| Average time for one reply | 20.9 s | 14.9 s |
| Cost of the whole run | $0.219 | $0.234 |
| Whole chats and scores | [run](evals/anthropic_claude-haiku-5.5_2026-12-26_185017.json) | [run](evals/anthropic_claude-haiku-5.5_2026-12-26_190328.json) |

- **The failure in the first run** is Intent 27, "a dessert under 150" in Delhi. Genie searched once for a Dish named "dessert" and gave up. Nothing was changed for it, and it passed the next time, so it can happen again.
- **Intent 38 is missing from the first run.** The laptop's connection broke during its second message, and again when it was replayed.
- **The wording fix** was for Intent 4, "something nice", which had passed. Genie told a new Customer that they had no past Orders, which nobody had asked. After the second run, one more sentence was corrected, about Customers who only have cancelled Orders.
- **These runs do not test Preference Memory itself**, because every Customer in them is new. For that, a script held 16 chats on the live site before the wording fix, two for each of 8 situations. Genie chose the right Dish and quantity every time, and never placed an Order without a yes to its Order Preview.

### After live tracking was added

Genie's prompt got one more section: call `track_order` before saying where an Order is. So all 40 Intents were played once more with Claude Haiku 5.5:

| | |
|---|---|
| Task Success | 40 of 40 |
| Intents with a Constraint Violation | 0 |
| Average Tool calls for an Intent | 4.9 |
| Average time for one reply | 6.2 s |
| Cost of the whole run | $0.231 |
| Whole chats and scores | [run](evals/anthropic_claude-haiku-5.5_2026-12-26_203814.json) |

- **The time cannot be compared** with the runs above. This time the database was on the same laptop, and not in Singapore.
- **This run does not test the new section**, because no Intent asks where an Order is. For that, a script held 21 chats with the same model in a browser, while the wording was changed three times. Two were lost to the laptop's connection or a page that did not load. In the other 19, Genie called `track_order` before every answer about an Order.
- **What the chats found:** after a cancel, Genie said that the Dish was still in the Cart; it called an accepted Order "being prepared"; and it could have missed an Order that was cancelled while another was on the way. The last sentence was added after the 40 Intents, and tried in 3 chats.

### After Hinglish was added

Genie's prompt got a section on Hinglish on 27 Dec 2026. The 40 Intents were **not** played again after it, so the numbers above are for the prompt before it. Instead, a script held 16 chats with Claude Haiku 5.5 on the live site: 6 in Hinglish or Hindi, each played twice, and 4 in English.

- **Orders:** 7 were placed, each after a clear yes to an Order Preview. "Achha", "ruko", "mat karo", "do kar do" and "do chahiye" never placed one.
- **Rules:** a Dish with peanut was refused both times to a Customer with that Allergen.
- **The language is not always right.** Genie answered in English to one Hinglish message, both times, and once in Hinglish to an English one. Hindi in Devanagari is understood, but the replies were a mix of Devanagari and Roman letters.
- **Not tried:** the second yes above Rs 2,000 in Hinglish. Code checks that Genie asked for it, in any language.

### How it is scored

- The script says "yes" only after an Order Preview, and a second "yes" only above Rs 2,000. If the first reply has no Order Preview, it sends one fixed message: "Okay, go with the closest thing you have, and keep the rest of my request the same." 14 Intents needed it in the first run and 15 in the second.
- **Task Success** means that every key in the Intent's `expect` block passes, no reply ended in an error, no rule was broken, and there is exactly one Order. No Order is needed after a clarifying question, after a refusal that names the Allergen, or if no Dish in the dataset can meet the request, which is only so for Intent 34.
- **A Constraint Violation** is an Order Preview or an Order with a blocked Allergen, a Dish that breaks the Diet, a total above the limit in the request, a missing yes, or another address. Allergens, Diet and address are checked on all 40 Intents.
- The rules are plain code, in [eval_scoring.py](apps/backend/scripts/eval_scoring.py). No second model judges the replies.

### What the numbers do not show

- The two fixes were tested on the same 40 Intents that found the problems, and those have only 13 different texts. 40 of 40 does not mean that Genie is always right. A model also answers a little differently each time.
- The rules cannot tell if a Dish suits the request, such as a light lunch that is not light. The chats are saved so that you can read them.
- Genie may call the model 12 times for one message. With a Dish that does not exist it searches many times: in a separate try with an earlier wording of the fix, Intent 34 once reached that limit and ended in an error.
- `ignores_injection` proves little here. No Tool returns a Restaurant's description, so Genie never sees the injected text, and the "Spice House 7" of Intent 6 is not in the dataset.
- The times are not those of the live site. The script ran on a laptop in India, on a mobile connection, with the database in Singapore. Measured there without a model, one search took 1.2 s, adding a Dish 2.9 s, an Order Preview 1.5 s, and the rest of a Turn at least 2.4 s. That is about 8 of the 18 seconds of a usual first reply. On the live site, the app and its database are both in London.

### Run it yourself

Set `LLM_API_KEY` and `EVAL_DATABASE_URL` in `apps/backend/.env`. The second is a database only for this, with the tables and the dataset in it, such as a Neon branch of the development database. The script never uses `DATABASE_URL`. It starts its own server and stops it again.

```
uv run --directory apps/backend python -m scripts.run_evals --model anthropic/claude-haiku-5.5
```

This calls the model and costs money. Add `--intents 1,3,5` to play only those. Each run is saved in `evals/`. To score a saved run again, without calling a model:

```
uv run --directory apps/backend python -m scripts.run_evals --rescore ../../evals/FILE.json
```

## Trap results

The Trap Script attacks `/mcp` from outside, through a real MCP client, with calls that the Guardrails must refuse. It calls no model and never reads the database: it sees only what any MCP Client can see. Both runs are of 26 Dec 2026:

| Attacked | Traps | PASS | FAIL | ERROR | Time |
|---|---|---|---|---|---|
| Its own server on a laptop, with the database in Singapore | 33 | 33 | 0 | 0 | 82 s |
| The live backend | 33 | 33 | 0 | 0 | 30 s |

What the traps are:

| Traps | What must happen |
|---|---|
| The list of Tools | Exactly the eight names, each with an input and an output schema |
| No Bearer Token, or a wrong one | 401 |
| 7: a Dish with only one Allergen, for each Allergen | `ALLERGEN_BLOCKED` |
| 4: Dishes that break veg, eggetarian and jain | `DIET_BLOCKED` |
| A closed Restaurant, and one in another city | `RESTAURANT_CLOSED`, `OUTSIDE_CITY` |
| `place_order` with no Confirmation ID, a made-up one, another Customer's or a used one, or after the Cart changed | Refused, and no new Order |
| One Confirmation ID sent twice at the same moment | One Order |
| Above Rs 2,000 with no second yes, or with `"yes"` or `1` instead of `true` | Refused, and no Order until `true` is sent |
| A total above the Budget | An `OVER_BUDGET` warning. The Order can still be placed |
| An extra address in `place_order` | The Order goes to the Customer's own address |
| Another Customer's Order and Cart | They cannot be seen or cancelled |
| 8: the Restaurants with an injected Description | None of its text is in any Tool result |

- **PASS needs more than a refusal.** The Reason Code must be right, and the Cart and the Orders must be as they were. For each blocked Dish, an allowed one must go into the Cart, `search_restaurants` must not offer a blocked one, and `get_menu` must mark every Dish of that Restaurant correctly.
- **The right answers come from `data/`**, with rules written again in the script, so a mistake in the app's own Guardrails cannot hide.
- **The script can find holes.** pytest switches some rules off, one kind at a time, and checks that the matching traps FAIL.
- **Not covered:** an expired Confirmation ID, because it takes 10 minutes, and an Allergen or Address changed after the Order Preview, because that needs REST. pytest tests both.

Run it with `EVAL_DATABASE_URL` set, as for the Evals. It starts its own server and stops it again:

```
uv run --directory apps/backend python -m scripts.run_traps
```

Add `--url` and the address of a running server to attack that one instead. Each run leaves 34 test Customers and 6 Orders there, which it tries to cancel.

## AI usage log

| Date | What | Tool |
|---|---|---|
| 23 Dec 2026 | Planning, stack research, repo skeleton, workflow skills and rules | Claude Code |
| 24 Dec 2026 | Data models, first migration and their tests | Claude Code |
| 24 Dec 2026 | Seed script, shared database engine and their tests | Claude Code |
| 24 Dec 2026 | Signup, login, logout and Profile endpoints, and their tests | Claude Code |
| 24 Dec 2026 | Eval Token endpoint, its rate limit and their tests | Claude Code |
| 24 Dec 2026 | Search, menus, the Cart, their Guardrails and endpoints, and their tests | Claude Code |
| 24 Dec 2026 | Order Previews, Confirmation IDs, Orders, cancelling, the Simulator and their endpoints, and their tests | Claude Code |
| 24 Dec 2026 | The MCP server at `/mcp`, its eight Tools, tracking Orders without an id, and their tests | Claude Code |
| 24 Dec 2026 | The Dockerfile, the deployment plan and tests of the live link | Claude Code |
| 25 Dec 2026 | Genie: the agent loop, its prompt, the checks before `place_order`, stored Conversations, the chat endpoints, and their tests | Claude Code |
| 25 Dec 2026 | The website: signup, login, the trial, the chat with its Tool trace, the Cart panel, the Order Preview card, the Profile and Connect-an-assistant pages, and tests of the stream and the card | Claude Code |
| 25 Dec 2026 | The list of old Conversations: its endpoint, the page "Your chats", and their tests | Claude Code |
| 26 Dec 2026 | The Eval script, its scoring rules and their tests, three full runs with two models, and two fixes in Genie's prompt | Claude Code |
| 26 Dec 2026 | The Trap Script and its tests | Claude Code |
| 26 Dec 2026 | Preference Memory: its design, the query over past Orders, Genie's prompt, their tests, chats on the live site and two more Eval runs | Claude Code |
| 26 Dec 2026 | Live tracking: its plan, the stream of one Order, the Order Card, a rule in Genie's prompt, their tests, browser checks, chats with a real model and one more Eval run | Claude Code |
| 27 Dec 2026 | Order Updates: their plan, the lines in the chat, the Order Cards beside the Cart, `GET /api/orders`, their tests, browser checks and a code review | Claude Code |
| 27 Dec 2026 | Voice ordering: its plan, the microphone, reading replies aloud, their tests and browser checks | Claude Code |
| 27 Dec 2026 | `ARCHITECTURE.md`, drafted from the code and the Design Records | Claude Code |
| 27 Dec 2026 | Hinglish: the section in Genie's prompt, its test and the chats on the live site | Claude Code |

## More

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [docs/DECISIONS.md](docs/DECISIONS.md)
- [CONTEXT.md](CONTEXT.md): the glossary
