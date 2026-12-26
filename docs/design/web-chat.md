# Web chat: design record

The website where a Customer orders through Genie: signup, login, a trial button, the chat with its Tool
trace, the Order Preview card and the Cart panel, live on Vercel. It covers the screens of M4 and G1, and
the signup and login half of M1. The Profile form and the Connect-an-assistant page are the next slice;
their decisions are in section 7. It changes no table, Tool, contract endpoint or Guardrail. Grilled on
25 Dec 2026.

The stack and the hosting are in `docs/DECISIONS.md`. The stream's events and endpoints are in
`genie.md`, section 4.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | The "Place order" button sends a chat message, "Yes, place the order". It does not call `POST /api/orders`. | There is one path to an Order, and the Conversation records the yes. With a direct call Genie would not know that the Order exists, and could offer to place it again. The cost is a few seconds of model time for each click. |
| 2 | Only the newest Order Preview has a live button, and only until the next Customer message, a change to the Cart, or its expiry. | An old card would invite the Customer to agree to something that is no longer true. The server refuses it anyway; the page only avoids offering it. |
| 3 | Above Rs 2,000 a second button, with the exact total, appears only after `place_order` was refused with `HIGH_VALUE_NOT_ACKNOWLEDGED`. | One click must never count as both confirmations. The page follows the refusal and does not compare the total itself, so the threshold stays in one place. |
| 4 | In the Cart panel a Customer can change a quantity or remove a Dish, and nothing else. | Going from 2 to 3 should not cost a model call, and a blocked Dish can be removed in one tap. Adding Dishes there would need menu screens, and a second order button would be a second path to an Order. |
| 5 | The Cart panel is locked while Genie is answering. | Genie could otherwise preview a Cart that is changing under it. |
| 6 | "Try it without signing up" makes a Trial Customer through `POST /api/eval/token`, always `veg`, with a `peanut` Allergen, in Bengaluru, Budget Rs 500. | Signup asks for eight things before a judge sees Genie once. A fresh Customer for each visitor means that two judges never share a Cart, as they would with one demo login. This Profile makes the Guardrails easy to see. |
| 7 | The Bearer Token and the current `conversation_id` are kept in `localStorage`. | A refresh keeps the login and the chat, with no backend change. The cost is that a script injected into our page could read the token, so untrusted text is never rendered as HTML (decision 8). |
| 8 | Genie's replies show bold text and lists through `react-markdown`, with links and images off. Everything else is plain text. | A Description can carry instructions, and a model could repeat them. A link or image in a reply could then lead the Customer away or send data out. |
| 9 | There is a "New chat" button, and since 25 Dec 2026 a list of old Conversations at `/chats`. | See "Old Conversations" in `docs/DECISIONS.md`. |
| 10 | No component kit, state library or data-fetching library. | The site needs buttons, inputs, one card and one panel. Each library is more code for the author to explain. |
| 11 | The site calls `/api` on its own address, and Vercel passes it on. If the stream does not arrive in pieces that way, only the chat call goes straight to the backend, which then allows the site's address (CORS). | One address needs no CORS, and it also works as the base URL for the organisers' tests. Streaming is a requirement we treat as mandatory, so it has a way out. |

## 1. Pages

| Path | Shows |
|---|---|
| `/login` | login, a link to signup, and the trial button |
| `/signup` | email, password, city, area, street, Diet, Allergens, Budget |
| `/` | the chat and the Cart; without a Bearer Token it goes to `/login` |
| `/chats` | the old Conversations; opening one goes to `/`. Without a Bearer Token it goes to `/login` |

City is a choice of the six. Area is free text, because the server accepts any. For Allergens the Customer
must pick some or tick "None": an empty list is never sent by accident. A Trial Customer sees their
Profile and the line "This is a trial. Sign up to use your own address and Diet."

A 401 on any call forgets the token and goes to `/login`. A 404 on the saved Conversation starts a new one.

## 2. The chat stream

```ts
type StreamEvent =
  | { type: "conversation"; conversation_id: string }
  | { type: "text"; text: string }
  | { type: "tool_call"; call_id: string; name: string; arguments: Record<string, unknown> }
  | { type: "tool_result"; call_id: string; result: Record<string, unknown> | string | null; refused: boolean }
  | { type: "done"; input_tokens: number; output_tokens: number; seconds: number }
  | { type: "error"; message: string };
```

`GET /api/conversations/{id}` returns the same shapes, plus `customer_message` and `order_update`. So one list of
items draws the page, whether it came from the stream or from a refresh. An `order_update` never comes in the stream:
the page loads the Conversation again when an Order Status changes. See "Live tracking" in `docs/DECISIONS.md`,
decisions 10 to 13.

If the stream ends with neither `done` nor `error`, the page loads the Conversation and the Cart again. It
never sends the message again by itself: an Order may already have been placed.

## 3. The Order Preview card

```ts
type CardState = "live" | "ask_high_value" | "used" | "cart_changed" | "expired";

function cardState(items: ChatItem[], callId: string, cart: CartView, now: Date): CardState;
```

The state is worked out from the items, the Cart and the clock each time, and never stored. So it is also
right after a refresh.

| State | When | The card shows |
|---|---|---|
| `live` | the newest Order Preview, with no later Customer message, a Cart that still matches, and `expires_at` in the future | "Place order" |
| `ask_high_value` | the last answer to its Confirmation ID is the refusal in decision 3, with no later Customer message | "Yes, order for Rs 2,400" |
| `cart_changed`, `expired` | as named | why, and "Preview again", which is also a chat message |
| `used` | anything else | no button |

Typing "yes" does the same as the button. No button works while a Turn is running. The Confirmation ID is
never shown.

This is not a Guardrail. The checks that count are in the services and in `genie.md` section 2, and they
hold for a caller that never opens this page.

## 4. The Cart panel

It loads `GET /api/cart` when the page opens and after each Tool result of `add_to_cart` or `place_order`,
so it changes while Genie is still writing. Plus, minus and remove call `PUT /api/cart/items/{dish_id}`, and
the panel shows the Cart that comes back. A total is never worked out in the browser. A Dish with a
`reason_code` is marked, says why in words, and can only be removed.

The Order Cards stand above it: see "Live tracking" in `docs/DECISIONS.md`, decisions 7 and 14.

## 5. The Tool trace

One line for each Tool call, in plain words, such as "Searched for spicy veg Dishes under Rs 300: 14
Restaurants". Opening it shows the Tool's name, arguments and result, so a judge can see that it is
real MCP. A refusal gets its own calm wording, because it is often a Guardrail doing its work.

## 6. Look and feel

**"A good neighbourhood menu": warm, quick and clear.** For people in Indian cities ordering dinner, mostly
on a phone, and for judges who open the link for a few minutes.

| | |
|---|---|
| Theme | light only; a dark one would double every check |
| Accent | deep brinjal, for main actions only |
| Background | slightly warm off-white, with neutrals tinted the same way |
| Kept meanings | green for veg, red for non-veg and blocked, amber for warnings, always with words |
| Font | Anek Latin, which has a matching Devanagari for Hindi |
| Tone | friendly and brief, like Genie's replies; no mascot, no lamp, no jokes in errors |
| Laptop | the chat, with the Cart panel beside it |
| Phone | the chat fills the screen; a bar at the bottom, "3 Dishes, Rs 640", opens the Cart |

It should not look like a copy of a known food app (orange or red, rounded, busy), nor like a developer tool.
Exact colour values are set in the theme when built, with at least 4.5:1 contrast for text.

## 7. Settled for the next slice

The Connect page asks for the email and password again and calls `POST /api/auth/login`, which already
returns a new, separate Bearer Token. A "create a token" endpoint would let someone with a stolen token
make new ones for ever. Showing the website's own token would disconnect the MCP Client at logout. A Trial
Customer has no password, so they see their current token.

## Files and their roles

| File | Holds |
|---|---|
| `apps/web/src/api.ts` | every call to the backend, the Bearer Token and the 401 rule |
| `apps/web/src/stream.ts` | turns the bytes of `POST /api/chat` into `StreamEvent`s |
| `apps/web/src/orderPreview.ts` | `cardState` |
| `apps/web/src/trace.ts` | the plain words for each Tool call |
| `apps/web/src/speech.ts` | the browser's speech in and out: "Voice ordering" in [`DECISIONS.md`](../DECISIONS.md) |
| `apps/web/src/pages/` | login, signup, chat |
| `apps/web/src/components/` | messages, trace line, Order Preview card, Cart panel |
| `apps/web/vercel.json` | passes `/api/*` and `/mcp` to the backend, and every other path to the app |
| `apps/web/vite.config.ts` | does the same for `/api` on a laptop |

## Testing

Vitest proves the two parts where a mistake is hardest to see. For the stream: events split at any byte, a
₹ or a Hindi letter cut in half, keep-alive lines, and a stream that stops early. For `cardState`: every row
of the table in section 3, and that a page refresh gives the same state.

It does not prove that the page looks right, works on a phone or streams on the live link. A person checks
those, with one full Order, one refusal and one Order above Rs 2,000.

## Open

- ~~**Whether the stream arrives in pieces through Vercel**~~ It does, so decision 11 is not needed. The same
  message was sent once each way on 26 Dec 2026, and the Tool calls came one by one both times.
- **Why the reply's text comes almost all at once.** About 270 pieces came within 0.4 seconds, after 9 seconds of
  silence through Vercel and 5 straight from Northflank. So it happens before Vercel. The model or OpenRouter
  is the likely cause, but neither has been tested alone.
- **Whether Vercel ends a Turn that takes a minute.** The longest one measured took 20 seconds.
- **Whether every visitor through Vercel counts as one IP address** for the 200 Eval Tokens an hour. If so,
  trial visitors and the organisers' tests share one limit on the site's address. The backend's own address
  is not affected, and neither are signup and login.
- ~~**Whether `/mcp` works through Vercel.** `MCP_ALLOWED_HOSTS` may also need the site's hostname, or the
  answer is 421.~~ It works: on 25 Dec 2026 all eight Tools were listed there, and `MCP_ALLOWED_HOSTS` did not
  need the site's hostname.

## Traps

- **React's StrictMode runs effects twice in development.** A Turn started in an effect would be sent twice.
  Messages are sent only from click and submit handlers.
- **Closing the chat request stops the Turn on the server** (`genie.md` decision 9). A cleanup that aborts it
  on an ordinary render would cut Genie off.
- **A refresh during a Turn can give a 409 on the next message**, until the server has noticed that the old
  request is gone. The page keeps the typed text and says that Genie is still answering.
- **A Tool result can be plain text or null**, not only an object. Code that reads `result.confirmation_id`
  without checking crashes the whole page.
- **The rule for "every other path" in `vercel.json` must come last.** Otherwise `/api` gets the app's HTML
  with status 200.
- **A dead connection can stay open without a word.** Vite's dev server does this when the backend stops, and a
  phone that loses its network can too. The server sends a keep-alive every 15 seconds, so 40 seconds of silence
  counts as dropped. If Vercel holds the keep-alives back, a slow Turn would look dropped: check this together
  with the first point under "Open".
- **A wrong password is also a 401.** The rule in section 1 applies only to a call that sent a Bearer Token, or a
  typo on the Connect page would log the Customer out.
- **A Turn goes on when the Customer opens another page of the site.** The chat waits for it before it loads.
  Otherwise it would show half a Conversation and get a 409.
- **After a change of Profile, an Order Preview card can still look live.** `cardState` knows the Cart but not the
  Profile. The server refuses the Order, with `ADDRESS_CHANGED` for example, and Genie previews again.
- **The saved `conversation_id` can change under the chat page.** On "Your chats", a Customer can pick another chat
  before a new chat's first event arrives, and all tabs share the id. So the page remembers which Conversation it
  shows and sends to that one. The saved id only says what to load first: after a refresh, an older tab shows the
  chat that was opened last.
