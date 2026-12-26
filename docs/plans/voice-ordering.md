# Voice ordering: implementation plan

**No Design Record.** Planned from [`docs/DECISIONS.md`](../DECISIONS.md), "Voice ordering". This file adds no
decisions. "Decision 3" below means row 3 of that table.

Completing this plan lets a Customer order by speaking and hear Genie's reply. It is the bonus "voice ordering". All
code is in `apps/web`. There is no migration, no new dependency, and no change to a Tool, a contract endpoint, a
Guardrail or Genie's prompt.

Each step ends with the web check and one local commit.

---

## Steps

### ✅ 1. Commit this plan

**Proves:** nothing yet; it puts the plan and its decisions in the history.

**Files**
- create `docs/plans/voice-ordering.md`
- modify `docs/DECISIONS.md`

**Verify:** the staged diff holds only these two files.

**Blocked by:** none

### ✅ 2. Prepare a reply for reading aloud, and wrap the browser's speech

**Proves:** a reply becomes sentences that sound right.

**Files**
- create `apps/web/src/speech.ts`
- test `apps/web/src/speech.test.ts`

**Build:** `toSentences(reply)` removes the Markdown and gives one text for each sentence, with prices and minutes as
they are spoken. `speak(reply, onEnd)` and `stopSpeaking()` use the browser's speech synthesis. `startListening()` uses
its speech recognition, and `listenProblem(code)` gives the words for each way it can fail.

**Verify:** the web check. Tests: Markdown, lists, "Rs 1,250", "₹343", "35 min", a decimal, an emoji, an empty reply,
and each failure. pytest and vitest cannot prove that a real browser hears or speaks.

**Blocked by:** step 1

### ✅ 3. Add the microphone to the message box

**Status:** built, in one commit with step 4: the message box needs a prop that the page gives it. A script checked
every case below in Chrome, with scripted speech recognition and a faked API.

**Proves:** a Customer can send a message by speaking.

**Files**
- modify `apps/web/src/components/MessageBox.tsx`

**Build:** a microphone button beside Send (decision 7). The words appear in the box while they are heard, and are sent
at the end (decision 3). A second tap ends early. Typing, a Turn that starts, and leaving the page stop the listening
without sending. A failure shows its message and keeps what is in the box.

**Verify:** the web check, then a script in Chrome with a scripted speech recognition: heard and sent once; tapped
twice; nothing heard; microphone blocked; typing while it listens; no speech recognition in the browser; 360px.

**Blocked by:** step 2

### ✅ 4. Read the reply aloud

**Status:** built, and checked by the same script. Chrome's own voice also read a reply to the end, at volume 0.
Afterwards the author asked for decision 8, which is built and checked too.
The author then spoke to it and it works. Edge was not reported.

**Proves:** a spoken message gets a spoken reply.

**Files**
- modify `apps/web/src/pages/ChatPage.tsx`, `apps/web/src/components/MessageBox.tsx`

**Build:** `send` learns whether the message was spoken (decision 4). When its Turn has ended, the reply is read
(decision 5), with a line above the message box that says so and a button to stop. A new message, the microphone, "New
chat" and leaving the page stop it too.

**Verify:** the web check, then the script: a typed message is not read; a spoken one is, once; each way to stop it; a
Turn that ends after the page was left stays silent. ⚠ **a person must** speak to it and listen, in Chrome and in Edge.

**Blocked by:** step 3

### ✅ 5. Document it

**Proves:** the docs match what the site does.

**Files**
- modify `README.md`: "The website", and the row of the bonus
- modify `docs/design/web-chat.md`: the new file

**Verify:** read them against the code.

**Blocked by:** step 4

### ✅ 6. ⚠ Put it on the live link

**Status:** pushed on 27 Dec 2026, and both deploys succeeded. The author ordered by voice on the live site and it works.

**Proves:** it works on the public site, over HTTPS.

**Files:** none

**Build:** `/land` first. ⚠ **a person must** agree to one push of `main`.

**Verify:** ⚠ **a person must**, on the live site: order one Dish by voice only, with a spoken yes, and cancel it.

**Blocked by:** step 5

---

## A person must run

- [x] Speak to Genie and listen to the reply: step 4
- [ ] The same in Edge: step 4
- [x] Agree to the push: step 6
- [x] Order by voice on the live site: step 6

## Not in this plan

- **Hindi:** decision 6.
- **An Eval run:** neither the prompt nor a Tool changes.
- **The AI usage log:** `/land`.
