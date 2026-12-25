"""That the Profile is in the prompt. How well a model follows it is for the Evals."""

from app.agent.prompt import build_prompt
from app.models import Address, Profile


def prompt_for(**changes) -> str:
    fields = {"diet": "jain", "allergens": ["peanut", "tree_nut"], "budget": 450}
    address = Address(city="Pune", text="Flat 4, Camp", lat=18.5, lng=73.9)
    return build_prompt(Profile(**(fields | changes)), address)


def test_the_profile_is_in_the_prompt() -> None:
    lines = prompt_for().splitlines()

    assert "- Diet: jain" in lines
    assert "- Allergens: peanut, tree_nut" in lines
    assert "- Budget: Rs 450" in lines
    assert "- City: Pune" in lines


def test_no_allergens_and_no_budget_read_as_plain_words() -> None:
    prompt = prompt_for(allergens=[], budget=None)

    assert "- Allergens: none" in prompt.splitlines()
    assert "- Budget: not set" in prompt.splitlines()
    assert "[]" not in prompt
    assert "None" not in prompt


def test_a_budget_of_zero_is_a_budget() -> None:
    assert "- Budget: Rs 0" in prompt_for(budget=0).splitlines()
