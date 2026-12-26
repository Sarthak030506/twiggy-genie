# Preference Memory: design record

Genie knows the Customer's Usual from their past Orders, so "my usual" works and a message with nothing
to search for gets a better question. Covers G2. It adds one service function and one part of Genie's
prompt. It does not add a Tool, a table or a Guardrail, and it does not repeat a whole past Order.
Grilled on 26 Dec 2026.

That Preference Memory is a query over past Orders was settled in `docs/DECISIONS.md`. How Genie decides
to ask or act was settled in `genie.md`, decision 7 and section 3. This record adds to that and reverses
nothing.

---

## 0. Decisions settled

| # | Decision | Why |
|---|---|---|
| 1 | The Usual is the Dish found in the most Orders, not the last Order. Each Order counts once, whatever the quantity. Cancelled Orders do not count. | A usual is a habit, and trying one new Dish should not wipe it out. Counting quantities would turn five naan at one party into a habit. The cost is that a Customer whose taste changed hears the old Dish until the new one catches up. |
| 2 | The latest Order decides a tie. If two tied Dishes are in that same Order, the lower Dish id wins. | If every Dish was ordered once, the Usual comes from the last Order, which is the best guess left. The Dish id only makes the answer the same every time. |
| 3 | One Order is enough. Genie also gets the number of Orders, and says "last time you had" for one and "your usual" for more. | A wrong guess costs little, because nothing is ordered without a yes. With a minimum of three, Genie would say that it does not know the Customer while their Order is in the database. |
| 4 | "My usual" makes Genie act. A message with nothing to search for makes it offer the Usual inside the one question it already asks. A message with something to search for never brings up the Usual. | "Something nice" often means "not the same as always", so adding the Usual would be a poor guess. The cost is one more message before the Order Preview. |
| 5 | The service checks the Usual with `find_block()` and hands over the reason. For "my usual", Genie says why it is not possible and offers something close without adding it. Otherwise it does not mention a blocked Usual. | Without the check, Genie would offer a Dish from a closed Restaurant and then have to take it back. Moving on to the next Dish without a word would give the Customer something else under the name "my usual". |
| 6 | Genie remembers the quantity of the latest Order that had the Dish. It does not remember the other Dishes of that Order. | Someone who always orders for two expects two, and an unusual number shows in the Order Preview. Working out which Dishes belong together needs more rules, for a small gain. |
| 7 | The price is today's price of the Dish, never the one in the past Order. | An Order keeps its own copy of the price, which can be out of date. Genie needs today's price to keep a limit, as in "my usual, but under 200". |
| 8 | A Customer with no Usual is told so and asked what they are in the mood for. | Calling a popular Dish "your usual" would be untrue. |
| 9 | The Usual goes into Genie's prompt, not into a Tool. | The eight Tools are a fixed contract. The cost is that other MCP Clients do not get Preference Memory. |

## 1. The Usual

```python
class UsualView(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_name: str
    price: int               # whole rupees, today's price
    quantity: int            # from the latest Order that had this Dish
    order_count: int         # how many Orders had it
    reason_code: str | None  # set if the Customer cannot order it now


async def find_usual(session: AsyncSession, customer_id: uuid.UUID) -> UsualView | None:
    """None for a Customer with no Orders, or only cancelled ones."""
```

An Order counts as soon as it is placed, so it does not have to be delivered. A Dish belongs to one
Restaurant, so the Dish alone also gives the Restaurant.

`reason_code` is there to help Genie talk well, and protects nothing. The Guardrail in `add_to_cart`
decides again, as it does for every caller.

## 2. What Genie does with it

`run_turn()` reads the Usual where it reads the Profile, at the start of each Turn. `build_prompt()`
writes it next to the Profile, with the Dish id. Genie can then call `add_to_cart` at once. A search by
name could find the same Dish at another Restaurant.

| Customer says | The Usual | Genie |
|---|---|---|
| "my usual", "same as always" | can be ordered | acts: adds it with its quantity, shows the Order Preview and asks for a yes |
| "my usual" | blocked | says why, searches for something close, and offers it by name and price without adding it |
| "my usual" | none | says that it does not know their usual yet, and asks what they are in the mood for |
| "something nice", "I'm hungry" | can be ordered | asks: "Your usual Masala Dosa from X, or something different?" |
| "something nice" | blocked or none | asks what they are in the mood for, as before |
| "something spicy under 300" | any | acts on the request and does not mention the Usual |

The other rules of the prompt stay as they are. A limit in the message still holds for the Usual, and
Genie still asks before it replaces a Cart from another Restaurant.

## Files and their roles

| File | Holds |
|---|---|
| `apps/backend/app/services/preference_memory.py` | `find_usual` and `UsualView`; all the SQL |
| `apps/backend/app/agent/prompt.py` | the Usual in words, and the rules of section 2 |
| `apps/backend/app/agent/genie.py` | reads the Usual for each Turn |

## Testing

pytest proves the choice of the Dish: the most Orders wins, a large quantity does not, the latest Order
decides a tie, a cancelled Order does not count, and another Customer's Orders are never seen. It also
proves the latest quantity, today's price, each of the four reasons for a block, and None without Orders.
For the prompt it proves that the Usual, its block or its absence is in the text, and that a Turn passes
it on.

It does not prove that a real model follows section 2. Real chats do, played by hand with a Customer who
has Orders. The 40 Intents cannot test this feature, because every Eval Customer is new. A full Eval run
only shows whether the longer prompt broke something else.

## Open

Nothing.

## Traps

- **The yes to "your usual?" is not a yes to an Order.** If an older Order Preview is still valid in the
  same Conversation, a model could take that yes for it. The prompt must say that this yes only accepts
  the suggestion, because the check on `place_order` sees that a preview was shown and lets it through.
- **"My usual" gives nothing to search for.** Under the old rule Genie would ask a question, so the prompt
  must name it as a reason to act.
- **A model fills in a reason that it was not given.** Told only that the Usual was "none yet", Genie said
  that the Customer had not ordered "enough times", although one Order is enough. The prompt therefore says
  why there is none, and it must also be right for a Customer who only has cancelled Orders.
