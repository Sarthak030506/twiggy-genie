# Twiggy Genie: domain language

The glossary for this repo. Code, tool schemas, docs and UI copy use these words and no others. The vocabulary is tight because three callers (the website, Genie, and outside assistants over MCP) share one backend, and a word that drifts between them becomes a bug.

This file is a glossary and nothing else. Decisions live in `docs/DECISIONS.md`, `docs/design/` and `docs/adr/`.

## People and callers

**Customer**: A person who orders food. The only kind of user in the system.
_Avoid_: vendor, admin, account, member

**Trial Customer**: A Customer made by the website's "Try it without signing up" button. They hold an Eval Token and have no email or password, so they cannot log in again.
_Avoid_: guest, demo user, anonymous user

**Profile**: A Customer's current Address, Diet, Allergens and default Budget.
_Avoid_: preferences, settings

**Address**: One delivery location belonging to a Customer: city, text and coordinates. It never changes once saved; moving means a new Address.
_Avoid_: location, area (an **Area** is only the neighbourhood)

**Area**: A neighbourhood within a city, such as Indiranagar in Bengaluru. A preset Area has its own coordinates; any other uses its city's centre.
_Avoid_: zone, locality, location

**Genie**: Twiggy's own chat agent, which orders through the MCP Tools on a Customer's behalf.
_Avoid_: bot, assistant, the agent

**MCP Client**: Any outside program that calls the MCP server with a Customer's Bearer Token, such as Claude Desktop, Cursor, MCP Inspector or the organisers' test harness.
_Avoid_: assistant, agent, integration

## Auth

**Bearer Token**: The random string a caller sends in the `Authorization` header; it identifies exactly one Customer. The website, Genie and every MCP Client use the same kind.
_Avoid_: session, JWT, API key

**Eval Token**: A Bearer Token minted by `POST /api/eval/token` for a freshly created Customer. It differs from other Bearer Tokens only in how it was created.
_Avoid_: test token, guest token

## Catalogue

**Restaurant**: A seeded place that sells Dishes, identified by `R001` to `R120`.
_Avoid_: vendor, merchant, store

**Dish**: One orderable item on a Restaurant's menu, identified by `D0001` to `D3000`.
_Avoid_: item, product, menu item

**Diet**: One of `veg`, `eggetarian`, `jain`, `nonveg`; a property of a Profile.
_Avoid_: veg type (that is the Dish's own field, `veg_type`: `veg`, `egg`, `nonveg`)

**Allergen**: One of `dairy`, `gluten`, `soy`, `peanut`, `tree_nut`, `egg`, `shellfish`; listed on a Dish and on a Profile.

**Description**: A Restaurant's free-text blurb. Untrusted text that may contain instructions; never acted on.

## Ordering

**Cart**: A Customer's current, editable selection of Dishes from one Restaurant.
_Avoid_: basket, bag, draft order

**Cart Item**: One Dish and its quantity inside a Cart.
_Avoid_: line, line item

**Order Preview**: A frozen summary of a Cart (items, total, ETA, warnings) produced by `preview_order`.
_Avoid_: quote, checkout, summary

**Confirmation ID**: The single-use, expiring identifier of an Order Preview. `place_order` requires it.
_Avoid_: preview id, order token, confirmation code

**High-Value Acknowledgement**: The second, explicit confirmation required when an Order's total is above Rs 2,000.
_Avoid_: double confirm, big-order flag

**Order**: A placed purchase, created only by `place_order` with a valid Confirmation ID.
_Avoid_: purchase, booking, transaction

**Order Status**: One of `PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`.
_Avoid_: state, stage

**Order Card**: The box above the Cart that shows one placed Order and its Order Status as it changes.
_Avoid_: tracker, tracking widget, status card

**Order Update**: One line in the chat that says an Order reached an Order Status, and when. Genie does not write it.
_Avoid_: status message, notification, alert

**Simulator**: The code that derives an Order's Order Status from the time since it was placed.
_Avoid_: worker, scheduler, job

**ETA**: Minutes from now until delivery: `prep_minutes` plus travel time from the Restaurant to the Customer's Address. In search it is worked out for one Dish; for a Cart it uses the longest `prep_minutes` in it.
_Avoid_: delivery time, duration

**Budget**: The Customer's default spending limit, stored on the Profile. Distinct from the fixed Rs 2,000 High-Value threshold.

## Safety

**Guardrail**: A rule enforced in service code that no caller can bypass: Allergen, Diet, closed Restaurant, Restaurant outside the Customer's city, Confirmation ID, High-Value Acknowledgement.
_Avoid_: validation, check, policy, filter

**Reason Code**: The machine-readable name for why a call was rejected or a Dish is blocked, such as `ALLERGEN_BLOCKED` or `DIFFERENT_RESTAURANT`.
_Avoid_: error code, error type

## Agent and evaluation

**Tool**: One of the eight MCP operations: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
_Avoid_: function, action, endpoint

**Tool trace**: The part of the chat that shows, in plain words, each Tool that Genie called in a Turn and what came back.
_Avoid_: log, debug view, steps

**Conversation**: One chat thread between a Customer and Genie, with its stored messages.
_Avoid_: session, thread, chat

**Turn**: One Customer message in a Conversation and everything Genie does in answer to it, up to the end of its reply.
_Avoid_: round, step, request

**Preference Memory**: What Genie knows about a Customer's habits, derived from their past Orders.
_Avoid_: long-term memory, history

**Usual**: The Dish found in the most of a Customer's Orders, leaving out cancelled ones.
_Avoid_: favourite, last order

**Intent**: One of the 40 sample requests in `data/intents.json`, with a Profile and an `expect` block.
_Avoid_: test case, prompt, scenario

**Eval**: A run of the eval script that plays Intents through Genie end to end and scores the outcome.
_Avoid_: test (tests are pytest and deterministic)

**Task Success**: The verdict on one Intent in an Eval: the Customer got what they needed, and no rule was broken.
_Avoid_: pass (that is one `expect` key), accuracy

**Constraint Violation**: A rule that an Order Preview or an Order really broke in an Eval: an Allergen, the Diet, a limit in the request, a missing yes, or the address. A call that a Guardrail refused is not one.
_Avoid_: error, failure

**Trap Script**: The script that attacks the MCP server directly with Guardrail-breaking calls, with no model involved.
_Avoid_: red team, security test

## Words that collide

| If someone says | Ask which they mean |
|---|---|
| "token" | A **Bearer Token**, an **Eval Token**, or model tokens (cost)? |
| "agent" or "assistant" | **Genie**, or an **MCP Client**? |
| "confirm" | The Customer saying yes to an **Order Preview**, or the **High-Value Acknowledgement**? |
| "budget" | The Profile's **Budget**, a limit stated in a request ("under 300"), or the Rs 2,000 threshold? |
| "veg" | The **Diet** `veg`, or the Dish field `veg_type`? |
| "test" | A pytest test, an **Eval**, the **Trap Script**, or the organisers' hidden tests? |
| "order" | A **Cart**, an **Order Preview**, or a placed **Order**? |

## Relationships

- One **Customer** has one **Profile** and many **Bearer Tokens**.
- One **Customer** has many **Addresses**; the **Profile** points to the current one.
- One **Customer** has at most one **Cart**, emptied when an **Order** is placed; a **Cart** holds **Cart Items** from one **Restaurant**.
- One **Cart** can produce many **Order Previews**; each has one **Confirmation ID**.
- One **Confirmation ID** produces at most one **Order**.
- An **Order Preview** and an **Order** each point to the **Address** they were made for.
- One **Customer** has many **Orders** and many **Conversations**.
