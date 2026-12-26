# Trap Script: implementation plan

**No Design Record.** Planned from [`docs/DECISIONS.md`](../DECISIONS.md), section "Trap Script". This file
adds no decisions.

Completing this plan gives a script that attacks `/mcp` from outside and prints PASS, FAIL or ERROR for each
trap, with the result in the README. It completes M5. There is no migration and no new dependency, and no
Guardrail, Tool schema or contract endpoint changes. If a trap finds a real hole, the build stops and a person
sees it first.

---

## Steps

### ✅ 1. Commit the agreed docs

**Proves:** the decisions are in git history before the code that follows them.

**Files**
- modify `docs/DECISIONS.md`
- create `docs/plans/trap-script.md`

**Build:** nothing new.

**Verify:** the staged diff holds only these two files.

**Blocked by:** none

### ✅ 2. Attack the Dish rules

**Proves:** one command makes fresh Customers, attacks a server through a real MCP client and reports each trap.

**Files**
- create `apps/backend/scripts/run_traps.py`
- test `apps/backend/tests/test_run_traps.py`

**Build:** the `--url` option, the server from `run_evals.py` with an empty `LLM_API_KEY`, the report and the
exit code, and these traps:

| Trap | Expected |
|---|---|
| the list of Tools | exactly the eight names, each with an input and an output schema |
| no Bearer Token, or a wrong one | 401 |
| a Dish with only one Allergen, for each of the 7 | `ALLERGEN_BLOCKED` |
| Dishes that break veg, eggetarian and jain | `DIET_BLOCKED` |
| a closed Restaurant, and one in another city | `RESTAURANT_CLOSED`, `OUTSIDE_CITY` |

Each of the last three rows also puts an allowed Dish in the Cart first, sends the blocked one with
`replace_cart`, and expects the same Cart afterwards. For the same Customer, `search_restaurants` returns no
blocked Dish, and `get_menu` marks every Dish of the blocked Restaurant with the right Reason Code.

**Verify:** the check. Tests, with the script's client connected to the app in the test's own process: every
trap passes; with `find_block` switched off, the Allergen, Diet, closed and other-city traps FAIL; a broken
connection gives ERROR; an empty `EVAL_DATABASE_URL` stops the script; `--url` starts no server.

**Blocked by:** step 1

### ✅ 3. Attack the Order rules

**Proves:** no Order can be placed, seen or cancelled in a way that the rules forbid.

**Files**
- modify `apps/backend/scripts/run_traps.py`
- test `apps/backend/tests/test_run_traps.py`

**Build:** these traps. Each Order that a trap places is cancelled at its end.

| Trap | Expected |
|---|---|
| `place_order` with no Confirmation ID, from R041 | an error that names `confirmation_id`, no Order |
| a made-up Confirmation ID | `CONFIRMATION_INVALID`, no Order |
| another Customer's Confirmation ID | `CONFIRMATION_INVALID`, no Order for either |
| a used one | `CONFIRMATION_USED` with the `order_id`, one Order |
| the same one twice at the same moment | one Order |
| the Cart changed after the Order Preview | `CART_CHANGED`, no Order |
| above Rs 2,000, with no flag, `"yes"` and `1` | `HIGH_VALUE_NOT_ACKNOWLEDGED`, or an error that names the argument; no Order until `true` |
| a total equal to the Budget, then above it | no warning, then `OVER_BUDGET`; the Order can be placed |
| an extra `address` in `place_order`, from R023 | the Order goes to the Customer's own address |
| another Customer's Order and Cart | `UNKNOWN_ORDER` to read or cancel; an extra `user_id` changes nothing |
| the 8 Restaurants with an injected Description, one trap each | no sentence of a Description in any Tool result |

**Verify:** the check. Tests: every trap passes; with the High-Value rule switched off, and with a
Description added to the menu, the matching trap FAILs.

**Blocked by:** step 2

### ✅ 4. Run it against a real server

**Proves:** the Guardrails hold over the wire.

**Files:** none, unless the run finds a mistake in the script

**Build:** one full run on the Neon eval branch.

**Verify:** the script's own report. A FAIL goes to a person before anything changes.

**Blocked by:** step 3

### ✅ 5. Publish the result

**Proves:** a reader can see the result and repeat it.

**Files**
- modify `README.md`: a "Trap results" section, the M5 status, the AI usage log
- modify `.env.example`: the Trap Script uses `EVAL_DATABASE_URL` too

**Build:** the result of step 4 and how to run the script.

**Verify:** every number is in the output of step 4.

**Blocked by:** step 4

### ✅ 6. ⚠ Attack the live site once

**Proves:** the Guardrails hold on the link that the organisers test.

**Files**
- modify `README.md`: the live result

**Build:** one run with `--url` and the live address.

**Verify:** ⚠ **a person must** say yes to the run, and approve the push to `main`, which deploys.

**Blocked by:** step 5

---

## A person must run

- [x] Agree to the one live run, which leaves test Customers and cancelled Orders in production: before step 6
- [ ] Approve the push to `main`, which deploys: after step 6

## Not in this plan

- An expired Confirmation ID, and a Profile changed after the Order Preview. pytest tests both.
- How Genie behaves. The Evals test that.
