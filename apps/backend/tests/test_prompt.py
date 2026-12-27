"""That the Profile and the Usual are in the prompt. How well a model follows it: the Evals."""

from app.agent.prompt import build_prompt
from app.models import Address, Profile
from app.services.preference_memory import UsualView


def prompt_for(usual: UsualView | None = None, **changes) -> str:
    fields = {"diet": "jain", "allergens": ["peanut", "tree_nut"], "budget": 450}
    address = Address(city="Pune", text="Flat 4, Camp", lat=18.5, lng=73.9)
    return build_prompt(Profile(**(fields | changes)), address, usual)


def test_the_profile_is_in_the_prompt() -> None:
    lines = prompt_for().splitlines()

    assert "- Diet: jain" in lines
    assert "- Allergens: peanut, tree_nut" in lines
    assert "- Budget: Rs 450" in lines
    assert "- City: Pune" in lines


def test_genie_is_told_to_look_before_it_says_where_an_order_is() -> None:
    assert "Always call track_order before you say where an Order is" in prompt_for()


def test_genie_is_told_to_ask_before_it_adds_a_different_dish() -> None:
    prompt = " ".join(prompt_for().split())  # without the line breaks

    assert "do not call add_to_cart or preview_order before they agree" in prompt


def test_genie_is_told_how_to_read_hinglish() -> None:
    prompt = " ".join(prompt_for().split())  # without the line breaks

    assert "Reply in the language of the Customer's latest message" in prompt
    assert '"Do kar do" and "do chahiye" change the quantity to 2' in prompt
    assert '"mat karo", "rehne do" and "achha" alone are not a yes' in prompt


def test_no_allergens_and_no_budget_read_as_plain_words() -> None:
    prompt = prompt_for(allergens=[], budget=None)

    assert "- Allergens: none" in prompt.splitlines()
    assert "- Budget: not set" in prompt.splitlines()
    assert "[]" not in prompt
    assert "None" not in prompt


def test_a_budget_of_zero_is_a_budget() -> None:
    assert "- Budget: Rs 0" in prompt_for(budget=0).splitlines()


def usual_line(**changes) -> str:
    fields = {
        "dish_id": "D0001",
        "dish_name": "Mysore Masala Dosa",
        "restaurant_name": "Chaat Hub 1",
        "price": 343,
        "quantity": 2,
        "order_count": 3,
        "reason_code": None,
    }
    prompt = prompt_for(UsualView(**(fields | changes)))
    return next(line for line in prompt.splitlines() if line.startswith("- Usual:"))


def test_the_usual_is_in_the_prompt() -> None:
    line = "- Usual: 2 x Mysore Masala Dosa (D0001) from Chaat Hub 1, Rs 343 each, in 3 past Orders"

    assert usual_line() == line
    assert usual_line(order_count=1).endswith(", in 1 past Order")


def test_a_blocked_usual_comes_with_its_reason() -> None:
    assert usual_line(reason_code="RESTAURANT_CLOSED").endswith(
        "It cannot be ordered now: This Restaurant is closed and is not taking Orders."
    )


def test_no_usual_reads_as_plain_words() -> None:
    line = "- Usual: none yet, because they have no past Order, or only cancelled ones"

    assert line in prompt_for().splitlines()
