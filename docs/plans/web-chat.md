# Web chat: implementation plan

**Design Record:** [`docs/design/web-chat.md`](../design/web-chat.md). This file adds no decisions.

Completing this plan puts a website on Vercel where a Customer signs up, logs in or starts a trial, and
orders by chatting with Genie. It covers the screens of M4 and G1, and the signup and login half of M1.
There is no migration, and the backend changes only if step 4 is needed.

"The web check" means these three, all green, run in `apps/web`:

```
npm run lint
npm test
npm run build
```

Each step ends with the web check green and one local commit. The local UI skills to use are named in the
steps.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the design and plan are in git history before the code that follows them.

**Files**
- commit `CONTEXT.md`, `docs/DECISIONS.md`, `docs/design/web-chat.md`, `docs/plans/web-chat.md`

**Build:** nothing new. The files exist and are uncommitted.

**Verify:** the staged diff holds only these four files and no secret.

**Blocked by:** none

### ✅ 2. Scaffold the web app

**Proves:** `apps/web` builds, lints and tests, and shows one page in our font and colours.

**Files**
- create `apps/web/package.json`, `apps/web/package-lock.json`, `apps/web/index.html`,
  `apps/web/tsconfig*.json`, `apps/web/vite.config.ts` and the lint settings, from the `react-ts` template
- create `apps/web/src/main.tsx`, `apps/web/src/App.tsx`, `apps/web/src/index.css`
- modify `apps/web/README.md`, `Makefile`, `CLAUDE.md` (the commands only)

**Build:** Vite's `react-ts` template with its demo content removed. Add `tailwindcss`,
`@tailwindcss/vite`, `react-router`, `react-markdown`, `@fontsource-variable/anek-latin` and `vitest`, and
nothing else. The theme in `index.css` holds the colours from design section 6. The dev server passes `/api`
to `http://localhost:8000`. `make web` and `make check-web` are shortcuts. Read the current docs of each
library first. Skills: `frontend-design`, `vercel-react-best-practices`.

**Verify:** the web check, with one small test so that `npm test` has something to run. Open the page with
`npm run dev`. The text colours have at least 4.5:1 contrast on their backgrounds.

**Blocked by:** step 1

### 3. ⚠ Deploy the bare page to Vercel

**Status:** live at https://twiggy-genie-rosy-eight.vercel.app. The pages, `/api/eval/token` and `/mcp` work there.
Vercel passes the stream on in pieces. A long Turn and the visitors' addresses are open.

**Proves:** whether a Turn streams through Vercel, and whether `/api` and `/mcp` work on the site's address.

**Files**
- create `apps/web/vercel.json`

**Build:** `/api/*` and `/mcp` go to the live backend, and every other path to `index.html`, in that order.

**Verify:** the web check. ⚠ **a person must** push `main`, then create a Vercel project from the repo with
the root directory `apps/web`, and open the page. Then, with `https://YOUR_SITE`:
- get an Eval Token from `/api/eval/token`;
- run the README's `curl -N` chat command: the text must arrive in pieces, not in one block;
- send one that needs several Tool calls, and see it reach `done`;
- list the Tools at `/mcp` with MCP Inspector: 421 means that `MCP_ALLOWED_HOSTS` needs the site's hostname;
- call `/api/profile` from the laptop's network and from a phone's mobile data, and compare the addresses in
  Northflank's logs: the same one twice means that visitors share the Eval Token limit.

An agent can run the `curl` commands once it has the URL. Record the answers in the design's "Open" section.

**Blocked by:** step 2

### 4. Let the site call the chat directly (only if step 3 did not stream)

**Status:** not needed. Vercel does not hold the stream back: see "Open" in the design.

**Proves:** a browser on the site's address can stream a Turn from the backend's address.

**Files**
- modify `apps/backend/app/main.py`, `apps/backend/app/core/settings.py`, `.env.example`
- test `apps/backend/tests/test_cors.py`

**Build:** design decision 11: the backend allows the site's address, read from a setting, for the methods and
headers the chat needs. Skip this step if step 3 streamed, and say so in the plan.

**Verify:** the check. Tests: the site's address is allowed, another one is not, and `/mcp` still answers 403
to a request with an `Origin` header. ⚠ **a person must** set the variable in Northflank.

**Blocked by:** step 3

### ✅ 5. Call the backend and read the stream

**Proves:** the bytes of a Turn become the right events, however they are cut.

**Files**
- create `apps/web/src/types.ts`, `apps/web/src/api.ts`, `apps/web/src/stream.ts`
- test `apps/web/src/stream.test.ts`

**Build:** the types from design section 2, one function for each endpoint the site uses, the Bearer Token and
`conversation_id` in `localStorage`, and the 401 rule. `stream.ts` turns a response body into `StreamEvent`s.
See design decision 7.

**Verify:** the web check. Tests: events cut at every possible byte; a ₹ and a Hindi letter cut in half;
keep-alive lines ignored; two events in one read; a stream that stops early ends without `done`.

**Blocked by:** step 2

### ✅ 6. Work out the Order Preview card and the Tool trace lines

**Proves:** from the saved items alone, the page knows which button to show and what each Tool call did.

**Files**
- create `apps/web/src/orderPreview.ts`, `apps/web/src/trace.ts`
- test `apps/web/src/orderPreview.test.ts`, `apps/web/src/trace.test.ts`

**Build:** `cardState` from design section 3, and one function that gives the plain words for a Tool call and
its result, for all eight Tools and for refusals. Both are plain functions without React.

**Verify:** the web check. Tests for `cardState`: each row of the table; an older card next to a newer one; a
Cart with another quantity; the exact moment of expiry; the refusal for another Confirmation ID; the same
answer for streamed and for saved items. Tests for the trace: each Tool, a refusal, and a result that is text
or null.

**Blocked by:** step 5

### ✅ 7. Add login, signup and the trial

**Proves:** a new visitor reaches the chat page in one of three ways, and a refresh keeps them there.

**Files**
- create `apps/web/src/pages/LoginPage.tsx`, `apps/web/src/pages/SignupPage.tsx`,
  `apps/web/src/pages/ChatPage.tsx` (the Profile and a "Log out" button only)
- modify `apps/web/src/App.tsx`

**Build:** the pages and paths from design section 1, and the trial from decision 6. Skill:
`frontend-design`.

**Verify:** the web check. In a browser, against the local backend: sign up; log out; log in; a wrong
password; an email already in use; signup with no answer about Allergens; the trial; a refresh; a token that
is not valid.

**Blocked by:** step 5

### 8. ⚠ Chat with Genie

**Status:** built, and tested in a browser with a scripted model. The check with a real model is open.

**Proves:** a Customer can hold a Conversation in the browser, with each reply appearing as it is written.

**Files**
- modify `apps/web/src/pages/ChatPage.tsx`
- create `apps/web/src/components/Messages.tsx`, `apps/web/src/components/MessageBox.tsx`,
  `apps/web/src/components/TraceLine.tsx`

**Build:** send a message, show its events as they arrive, show the Tool trace from design section 5, draw a
saved Conversation after a refresh, and "New chat". Replies follow design decision 8. Skills:
`frontend-design`, `vercel-react-best-practices`.

**Verify:** the web check. ⚠ **a person must** chat with a real model on the laptop, which costs a little
credit: a vague request, a search, a refused Dish, a refresh, and a new chat.

**Blocked by:** steps 6 and 7

### 9. ⚠ Add the Cart panel

**Status:** built, and tested in a browser with a scripted model. The check with a real model is open.

**Proves:** the Cart on screen always matches the server's, whoever changed it.

**Files**
- create `apps/web/src/components/CartPanel.tsx`
- modify `apps/web/src/pages/ChatPage.tsx`

**Build:** design section 4, beside the chat on a laptop and behind the bottom bar on a phone. See decisions 4
and 5. Skill: `frontend-design`.

**Verify:** the web check. In a browser: plus, minus, remove, the quantity limit, an empty Cart, and a Dish that
became blocked after a Profile change over REST. ⚠ **a person must** see the panel change while Genie adds a
Dish, and see it locked until the Turn ends.

**Blocked by:** step 8

### 10. ⚠ Add the Order Preview card

**Status:** built, and tested in a browser with a scripted model. The check with a real model is open.

**Proves:** a Customer can place an Order in the browser, and only by agreeing to what is on screen.

**Files**
- create `apps/web/src/components/OrderPreviewCard.tsx`
- modify `apps/web/src/pages/ChatPage.tsx`

**Build:** the card and its buttons from design section 3, with the state from `cardState`. See decisions 1 to 3.
Skill: `frontend-design`.

**Verify:** the web check. ⚠ **a person must**, with a real model: place an Order with the button, and one by
typing "yes"; change the Cart after an Order Preview; double-click the button and see one message; place one
above Rs 2,000 with two separate yeses; refresh while a card is live.

**Blocked by:** step 9

### ✅ 11. Harden the screens

**Proves:** a dropped stream, an expired login, long names and empty states all leave a page that still works.

**Files**
- modify what fails in `apps/web/src/`

**Build:** go through the `harden` skill's lists and fix what fails. See the design's traps.

**Verify:** the web check. In a browser: stop the backend in the middle of a Turn, start it again and go on;
send a message during another tab's Turn; delete the token from `localStorage`; use only the keyboard; use
360px width and 200% zoom.

**Blocked by:** step 10

### ✅ 12. Review and polish

**Proves:** the screens pass the interface guidelines and look finished on a phone and a laptop.

**Files**
- modify what the review finds in `apps/web/src/`

**Build:** a review with `web-design-guidelines`, then the `polish` checklist from screenshots at 360, 768 and
1280px.

**Verify:** the web check, and one full Order again after the last change.

**Blocked by:** step 11

### ✅ 13. Document the site

**Proves:** a reader can open the site, run it on a laptop and deploy it.

**Files**
- modify `README.md`: the site's URL, running it, the Vercel settings, the M1, M4 and G1 status, the AI usage
  log

**Build:** only what was seen to work is marked as done.

**Verify:** the commands work as written, and the staged diff holds no secret.

**Blocked by:** step 12

### 14. ⚠ Test the live site

**Proves:** the site works for a stranger.

**Files:** none

**Build:** nothing new.

**Verify:** ⚠ **a person must** push `main`, open the site in an incognito window and on a real phone, start a
trial, ask for a Dish with peanuts, place an Order, and place one above Rs 2,000. The replies must stream.

**Blocked by:** step 13

---

## A person must run

- [x] Push `main`, create the Vercel project and share its URL: step 3.
- [x] Check `/mcp` on the site: step 3.
- [x] Check streaming through Vercel: step 3.
- [ ] Check a long Turn and the visitors' addresses on the site: step 3.
- [ ] Set the site's address in Northflank: step 4, only if that step is needed.
- [ ] Chat with a real model in the browser: step 8.
- [ ] Watch the Cart change while Genie works: step 9.
- [ ] Place Orders by button, by typing, and above Rs 2,000: step 10.
- [ ] Test the live site in an incognito window and on a phone: step 14.

## Not in this plan

- **The Profile form and the Connect-an-assistant page:** the next slice. Its decisions are in the design,
  section 7.
- **The list of old Conversations:** after the web slices. See "Scope" in `docs/DECISIONS.md`.
- **Live Order tracking (G3) and voice:** slices of their own.
- **The README's test logins:** a separate task, already planned for 26 Dec.
