# Web account pages: implementation plan

**Design Record:** [`docs/design/web-chat.md`](../design/web-chat.md), section 7. This file adds no
decisions.

Completing this plan lets a Customer read and change their Profile on the website, and connect an MCP
Client with a Bearer Token of its own. It completes the screens of M1. The backend does not change.

"The web check" means `npm run lint`, `npm test` and `npm run build` in `apps/web`, all green. Each step
ends with the type check and the tests it touches, and one local commit. The whole web check runs at the end.

---

## Steps

### ✅ 1. Commit this plan

**Verify:** the staged diff holds only this file.

### ✅ 2. Link the pages together

**Proves:** a Customer can move between the chat and the other pages without stopping a Turn.

**Files**
- create `apps/web/src/components/Header.tsx`
- modify `apps/web/src/pages/ChatPage.tsx`, `apps/web/src/App.tsx`, `apps/web/src/api.ts`

**Build:** one header with links to the chat, the Profile and "Connect an assistant", and "Log out". A Turn
goes on while another page is open, and the chat waits for it before it loads.

**Verify:** in a browser with a scripted model: leave during a Turn, come back, and see the whole reply.

**Blocked by:** step 1

### ✅ 3. Add the Profile page

**Proves:** a Customer can change their Address, Diet, Allergens and Budget, and Genie's Tools obey it.

**Files**
- create `apps/web/src/pages/ProfilePage.tsx`
- modify `apps/web/src/api.ts`, `apps/web/src/App.tsx`

**Build:** `GET` and `PATCH /api/profile`, with the fields from signup. The API returns the Address as one
text, but a change needs city, area and street. So the page shows the current Address, and "Change address"
opens empty fields. Without that, no Address is sent.

**Verify:** in a browser: change each field; clear the Budget; an empty address field; a refresh shows the
saved values; a Dish in the Cart becomes blocked after a new Allergen.

**Blocked by:** step 2

### ✅ 4. Add the Connect-an-assistant page

**Status:** built. The token was tested with MCP Inspector's command line on a laptop, and the live setup works in
Cursor.

**Proves:** an MCP Client gets its own Bearer Token, which still works after the website logs out.

**Files**
- create `apps/web/src/pages/ConnectPage.tsx`, `apps/web/src/components/CopyBlock.tsx`
- modify `apps/web/src/api.ts`, `apps/web/src/App.tsx`

**Build:** design section 7: the email and password again, then setups for Cursor and MCP Inspector that can
be copied. A Trial Customer sees their current token. The setups use the backend's own address, because
`/mcp` has not been tried through Vercel yet.

**Verify:** in a browser: a wrong password keeps the Customer logged in; the new token lists the Tools at
`/mcp`, also after logging out of the website. ⚠ **a person must** paste the setup into Cursor.

**Blocked by:** step 2

### ✅ 5. Harden and polish both pages

**Verify:** the `harden` and `polish` lists: no server, an expired token, keyboard only, 360px and 200% zoom.

**Blocked by:** steps 3 and 4

### ✅ 6. Document the pages

**Files**
- modify `README.md`: the M1 status, both pages, the AI usage log

**Blocked by:** step 5

---

## A person must run

- [ ] Paste the Cursor setup from the live site into Cursor, and order something: step 4.

## Not in this plan

- **A list of tokens, or ending one from the website:** the backend has no endpoint for it. A token of an MCP
  Client ends after 30 days.
