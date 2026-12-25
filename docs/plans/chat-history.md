# Chat history: implementation plan

**No Design Record.** Planned from [`docs/DECISIONS.md`](../DECISIONS.md), "Old Conversations". This file adds
no decisions.

Completing this plan lets a Customer see their old Conversations on the website and continue any of them. It
extends M4. There is no migration, and no Tool, contract endpoint or Guardrail changes.

"The web check" means `npm run lint`, `npm test` and `npm run build` in `apps/web`, all green. Each step ends
with the check or the web check, whichever covers its files, and one local commit.

---

## Steps

### ✅ 1. Commit this plan

**Proves:** nothing yet; it puts the plan and its decisions in the history.

**Files**
- create `docs/plans/chat-history.md`
- modify `docs/DECISIONS.md`

**Verify:** the staged diff holds only these two files.

**Blocked by:** none

### ✅ 2. List a Customer's Conversations in the service

**Proves:** one query gives a Customer's own Conversations, the latest first, and nobody else's.

**Files**
- modify `apps/backend/app/services/conversations.py`
- test `apps/backend/tests/test_conversations_service.py`

**Build:** `list_conversations(session, customer_id)` returns up to 50 rows, each with `conversation_id`,
`first_message` (the text of the first Customer message, at most 100 characters) and `last_message_at` (the
newest `created_at` of its messages). It joins `messages`, so a Conversation without any is left out.

**Verify:** the check. Tests: another Customer's Conversations are absent; a new message moves an old
Conversation to the top; an empty one is left out; the 51st is left out; a long first message is cut; replies
and Tool calls are never used as `first_message`.

**Blocked by:** step 1

### ✅ 3. Add `GET /api/conversations`

**Proves:** the list can be read over REST with a Bearer Token.

**Files**
- modify `apps/backend/app/api/routes/chat.py`
- test `apps/backend/tests/test_chat_routes.py`

**Build:** a route that calls `list_conversations` for the Customer of the Bearer Token and returns the
service's own view, as the Order routes do. A Customer with none gets an empty list.

**Verify:** the check, with tests for a 401 without a token, for two Customers who each see only their own, and
for an id from the list that `GET /api/conversations/{conversation_id}` opens. Then a real request against the
running server.

**Blocked by:** step 2

### ✅ 4. Add the "Your chats" page

**Status:** built. Tested in Chrome on a laptop with a scripted model; not yet with a real one.

**Proves:** a Customer can find an old Conversation, open it and continue it.

**Files**
- create `apps/web/src/pages/ChatsPage.tsx`
- modify `apps/web/src/App.tsx`, `apps/web/src/components/Header.tsx`, `apps/web/src/api.ts`,
  `apps/web/src/types.ts`, `apps/web/src/format.ts`
- test `apps/web/src/format.test.ts`

**Build:** `/chats`, for logged-in Customers only, with a "Your chats" link in the header. Each row is a button
with the first message on one line and the time of the last message. Pressing it calls `saveConversationId` and
goes to `/`, where `ChatPage` already loads the saved Conversation and waits for a running Turn. A function in
`format.ts` takes the time and `now`, and writes today, yesterday or the date, each with the time of day. An
empty list says so and links to the chat.

**Verify:** the web check, with tests of the three forms of the time and of midnight. ⚠ **a person must**, in a
browser: start two chats, open the first from the list, and continue it; Genie knows what was said before, and
that chat is now at the top.

**Blocked by:** step 3

### ✅ 5. Harden and polish the page

**Status:** built. Every check below was run by a script in Chrome; nobody has tried it on a real phone.

**Proves:** the page also works when something goes wrong, and on a phone.

**Files**
- modify `apps/web/src/pages/ChatsPage.tsx`, `apps/web/src/pages/ChatPage.tsx`, and
  `apps/web/src/components/Header.tsx` if its links do not fit

**Build:** the `harden` and `polish` lists: loading, no server with a way to try again, an expired token, a very
long first message, and one written in Hindi. In `ChatPage`, a new chat's id is saved only if no other chat was
picked since its Turn started.

**Verify:** the web check. ⚠ **a person must**, in a browser: go through these states, with the keyboard only,
at 360px and at 200% zoom. Also open another chat while Genie is answering, once at any moment and once right
after sending the first message of a new chat: the chat that was picked must open, not the running one.

**Blocked by:** step 4

### ✅ 6. Document the list

**Files**
- modify `README.md`: the M4 status, `GET /api/conversations` under "Chatting with Genie", the page under "The
  website", and the AI usage log
- modify `docs/design/web-chat.md`: decision 9 and the table of pages

**Proves:** the docs match what the site does.

**Verify:** the `curl` command in the README works as written against the running server.

**Blocked by:** step 5

---

## A person must run

- [ ] Continue an old chat with a real model: after step 4. It costs a little OpenRouter credit.
- [ ] Look at `/chats` on a real phone: after step 5.
- [ ] Push to `main`, which deploys the backend and the site, then open `/chats` on the live site: after step 6.
  Until both deploys have finished, the page can show an error.

## Not in this plan

- **Rename, delete and search:** see "Old Conversations" in `docs/DECISIONS.md`.
