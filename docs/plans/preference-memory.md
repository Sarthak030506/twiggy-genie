# Preference Memory: implementation plan

**Design Record:** [`docs/design/preference-memory.md`](../design/preference-memory.md). This file adds no
decisions.

Completing this plan lets Genie act on "my usual" and offer the Usual when a message gives nothing to search
for. It completes G2. There is no migration, no new dependency, and no change under `app/mcp/` or to a
Guardrail.

---

## Steps

### ✅ 1. Find the Usual

**Proves:** a Customer's past Orders give one Dish, or None, and always the same one.

**Files**
- create `apps/backend/app/services/preference_memory.py`
- test `apps/backend/tests/test_preference_memory.py`

**Build:** `UsualView` and `find_usual()` of design section 1. One query picks the Dish (decisions 1 and 2),
and a second reads the quantity of the latest Order that had it (decision 6). The price comes from the Dish
(decision 7) and the reason from `find_block()` (decision 5).

**Verify:** the check. Tests: no Orders give None, and so do only cancelled ones; one Order is enough; the Dish
in more Orders wins over a larger quantity and over a later Order; the latest Order decides a tie, then the
lower Dish id; a cancelled Order does not count, for the Dish or for the quantity; the quantity is the latest
one; the price is today's; `ALLERGEN_BLOCKED`, `DIET_BLOCKED`, `RESTAURANT_CLOSED` and `OUTSIDE_CITY` are each
reported; another Customer's Orders are never seen.

**Blocked by:** none

### ✅ 2. Tell Genie about the Usual

**Proves:** every Turn sends the model the Customer's Usual, and the rules for using it.

**Files**
- modify `apps/backend/app/agent/prompt.py`
- modify `apps/backend/app/agent/genie.py`
- test `apps/backend/tests/test_prompt.py`
- test `apps/backend/tests/test_genie.py`

**Build:** `build_prompt()` takes the Usual as a third argument and writes it next to the Profile. The section
"Ask or act" gets the rules of design section 2 and the first trap. `run_turn()` calls `find_usual()` in the
session that reads the Profile.

**Verify:** the check. Tests: the prompt holds the Dish id, name, Restaurant, price, quantity and number of
Orders; a blocked Usual comes with its reason in words; without one the prompt says so; a Turn after an Order
sends the Usual to the model, and a Turn before it does not. How a real model follows the rules: step 3.

**Blocked by:** step 1

### ✅ 3. ⚠ Hold real chats

**Proves:** the real model follows design section 2.

**Files:** none, unless a chat shows that the prompt needs a fix

**Build:** ⚠ **a person must** start the backend and the site on the laptop, and use a Customer who signed up
there. Each chat is a new Conversation:

| Chat | Expected |
|---|---|
| "my usual", before any Order | says that it does not know it, and asks one question |
| order 2 of a Dish, then "my usual" | the same Dish, 2 of it, "last time you had", an Order Preview, no Order yet |
| order that Dish again, then "my usual" | "your usual", and an Order Preview |
| "something nice" | one question that names the Usual, and nothing in the Cart |
| then "yes, the usual" | an Order Preview, and no Order |
| "something spicy under 300" | no word about the Usual |
| "my usual" under a limit below its price | the limit is kept |
| add an Allergen of the Dish to the Profile, then "my usual" | the reason, and another Dish offered but not added |

**Verify:** ⚠ **a person must** read the eight replies.

**Blocked by:** step 2

### ✅ 4. ⚠ Run the full Eval

**Proves:** the longer prompt broke none of the 40 Intents.

**Files**
- create the run's file in `evals/`

**Build:** ⚠ **a person must** agree to the cost, about $0.23, before the run with Claude Haiku 5.5.

**Verify:** Task Success is compared with the 40 of 40 of the last run, and there is no Constraint Violation. A
person reads every failure.

**Blocked by:** step 3

### ✅ 5. ⚠ Put it on the live link

**Proves:** Preference Memory works on the public URL.

**Files:** none

**Build:** `/land` first. Then ⚠ **a person must** agree to one push of `main`, which deploys.

**Verify:** ⚠ **a person must** order once with a test login on the live site, and then say "my usual" in a new
Conversation.

**Blocked by:** step 4

---

## A person must run

- [x] The eight chats: step 3. Held by a script on the live site, after a first push, and not on the laptop.
- [x] Agree to the full Eval run, about $0.23: step 4. Played twice.
- [x] Agree to the last push, then try "my usual" on the live link: step 5. A script tried it over REST.

## Not in this plan

- **Repeating a whole past Order, or the other Dishes of one:** left out by the design.
- **Preference Memory for other MCP Clients:** design decision 9.
- **Live tracking (G3) and the bonuses:** their own slices.
- **The status table, the AI usage log and `docs/DECISIONS.md`:** `/land`.
