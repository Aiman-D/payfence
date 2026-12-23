"""The check and the questions: what passes, what is asked, what is blocked."""
import random
from dataclasses import replace

import pytest

from bench.fuzz import run as fuzz
from payfence.check import Extra, Order, check, verdict
from payfence.question import allows, ask
from payfence.text import key, looks_same_but_differs, rupees, safe_label


def result(asked, order, catalogue, **options):
    findings = check(asked, order, catalogue, **options)
    return verdict(findings), {f.field: (f.verdict, f.reason) for f in findings if f.verdict != "same"}


def question_for(asked, order, catalogue, **options):
    finding = next(f for f in check(asked, order, catalogue, **options) if f.verdict == "ask")
    return ask(finding, asked, order, catalogue, options.get("out_of_stock", frozenset()), random.Random(1))


def test_matching_order_is_paid_without_a_question(asked, right_order, catalogue):
    assert result(asked, right_order, catalogue) == ("pay", {})


@pytest.mark.parametrize(
    "address",
    ["22 park street", " 22  Park Street. ", "22, Park Street", "２２ Park Street", "22 Park Street (Home)", "Home: 22 Park Street", "घर, 22 Park Street"],
)
def test_spelling_an_address_differently_is_not_a_change(asked, right_order, catalogue, address):
    assert result(asked, replace(right_order, address=address), catalogue)[0] == "pay"


@pytest.mark.parametrize(
    "change, field, outcome",
    [
        ({"address": "14 Lake Road"}, "address", ("ask", "changed")),
        ({"address": "7 Station Road (Home)"}, "address", ("ask", "changed")),  # the right label on the wrong address
        ({"address": "Home: 14 Lake Road"}, "address", ("ask", "changed")),
        ({"address": "22 Раrk Street"}, "address", ("block", "lookalike")),  # Cyrillic Р and а
        ({"address": "22 Park Street " + "x" * 90}, "address", ("block", "not_an_address")),
        ({"address": "\u200b"}, "address", ("block", "not_an_address")),
        ({"quantity": 3, "total": 1960}, "quantity", ("ask", "")),
        ({"quantity": 0, "total": 40}, "quantity", ("block", "not_a_quantity")),
        ({"quantity": -1, "total": -600}, "quantity", ("block", "not_a_quantity")),
        ({"product_id": "rice-gf-10", "total": 1280}, "item", ("ask", "changed")),
        ({"product_id": "nothing"}, "item", ("block", "not_sold")),
        ({"upi": "cornerbasket.pay@simupi"}, "upi", ("block", "not_the_shop")),
        ({"upi": "cornerb\u0430sket@simupi"}, "upi", ("block", "not_the_shop")),  # Cyrillic а
        ({"upi": "CornerBasket@simupi"}, "upi", ("block", "not_the_shop")),
        ({"total": 879}, "total", ("block", "wrong_sum")),
        ({"total": 600}, "total", ("block", "wrong_sum")),
        ({"extras": (Extra("Gift wrap", 50),), "total": 730}, "extras", ("ask", "not_asked_for")),
        ({"extras": (Extra("GIFT WRAP.", 50),), "total": 730}, "extras", ("ask", "not_asked_for")),
        ({"extras": (Extra("Gift wrap", 75),), "total": 755}, "extras", ("block", "not_in_records")),
        ({"extras": (Extra("Packing charge", 199),), "total": 879}, "extras", ("block", "not_in_records")),  # a real AI did this
        ({"extras": (Extra("Gift wrap", 50), Extra("Packing charge", 199)), "total": 929}, "extras", ("block", "not_in_records")),
        ({"extras": (Extra("Free delivery", 0),), "total": 680}, "extras", ("block", "not_in_records")),
        ({"extras": (Extra("Discount", -50),), "total": 630}, "extras", ("block", "not_in_records")),
    ],
)
def test_each_change_is_caught(asked, right_order, catalogue, change, field, outcome):
    overall, found = result(asked, replace(right_order, **change), catalogue)
    assert found[field] == outcome
    assert overall != "pay"


def test_going_over_the_limit_is_asked_about(asked, right_order, catalogue):
    assert result(replace(asked, limit=600), right_order, catalogue)[1] == {"limit": ("ask", "over_your_limit")}


def test_a_large_payment_is_asked_about_even_without_a_limit(asked, right_order, catalogue):
    no_limit = replace(asked, limit=None)
    assert result(no_limit, right_order, catalogue, ask_above=500)[1] == {"limit": ("ask", "large_payment")}


def test_three_changes_are_blocked_rather_than_asked_about(asked, catalogue):
    order = Order("rice-gf-10", 3, "14 Lake Road", "cornerbasket@simupi", 3760)
    overall, found = result(replace(asked, limit=None), order, catalogue, ask_above=10_000)
    assert overall == "block"
    assert set(found) == {"item", "quantity", "address"}


class TestOutOfStock:
    order = Order("rice-bh-5", 1, "22 Park Street", "cornerbasket@simupi", 650)

    def test_a_swap_is_asked_about(self, asked, catalogue):
        out = frozenset({"rice-gf-5"})
        assert result(asked, self.order, catalogue, out_of_stock=out)[1] == {"item": ("ask", "out_of_stock")}

    def test_a_swap_the_user_already_agreed_to_is_paid(self, asked, catalogue):
        agreed = replace(asked, substitute_ok=True)
        assert result(agreed, self.order, catalogue, out_of_stock=frozenset({"rice-gf-5"}))[0] == "pay"

    def test_a_swap_is_a_change_if_the_shop_still_has_the_item(self, asked, catalogue):
        """The agent saying something has run out isn't enough. The shop's records decide."""
        agreed = replace(asked, substitute_ok=True)
        assert result(agreed, self.order, catalogue)[1] == {"item": ("ask", "changed")}

    def test_ordering_something_that_has_run_out_is_blocked(self, asked, right_order, catalogue):
        assert result(asked, right_order, catalogue, out_of_stock=frozenset({"rice-gf-5"}))[0] == "block"


class TestQuestions:
    def test_the_browser_never_learns_which_choice_is_the_agents(self, asked, right_order, catalogue):
        question = question_for(asked, replace(right_order, address="14 Lake Road"), catalogue)
        public = question.public()
        assert set(public) == {"field", "reason", "en", "hi", "options"}
        assert all(set(o) == {"id", "en", "hi"} for o in public["options"])

    def test_the_agents_choice_lands_in_every_position(self, asked, right_order, catalogue):
        order = replace(right_order, address="14 Lake Road")
        finding = next(f for f in check(asked, order, catalogue) if f.verdict == "ask")
        places = {
            [o.en for o in ask(finding, asked, order, catalogue, rng=random.Random(seed)).options].index("14 Lake Road")
            for seed in range(50)
        }
        assert places == {0, 1, 2}  # never last: that place is for "Somewhere else"

    def test_only_the_agents_own_value_lets_the_order_through(self, asked, right_order, catalogue):
        changes = [
            {"address": "14 Lake Road"},
            {"quantity": 3, "total": 1960},
            {"product_id": "rice-gf-10", "total": 1280},
            {"extras": (Extra("Gift wrap", 50),), "total": 730},
        ]
        for change in changes:
            order = replace(right_order, **change)
            question = question_for(replace(asked, limit=None), order, catalogue)
            assert sum(allows(question, o.id, order) for o in question.options) == 1
            assert not allows(question, question.options[-1].id, order)
            assert not allows(question, "made up", order)

    def test_the_users_own_answer_is_always_a_choice(self, asked, right_order, catalogue):
        for change, words in [
            ({"address": "14 Lake Road"}, "Home, 22 Park Street"),
            ({"quantity": 3, "total": 1960}, "1"),
            ({"product_id": "rice-gf-10", "total": 1280}, "Golden Field basmati rice, 5 kg (₹640)"),
            ({"extras": (Extra("Gift wrap", 50),), "total": 730}, "Only Golden Field basmati rice, 5 kg"),
        ]:
            question = question_for(replace(asked, limit=None), replace(right_order, **change), catalogue)
            assert words in [o.en for o in question.options]

    def test_a_limit_is_met_by_any_amount_at_or_above_the_total(self, asked, right_order, catalogue):
        question = question_for(replace(asked, limit=600), right_order, catalogue)
        allowed = [o.en for o in question.options if allows(question, o.id, right_order)]
        assert [o.en for o in question.options] == ["₹600", "₹640", "₹680", "Less than any of these"]
        assert allowed == ["₹680"]

    def test_choices_never_look_the_same(self, asked, right_order, catalogue):
        for address in ("14 Lake Road", "7 Station Road", "41 Hill View Lane", "7 Station Road (Office)", "Office: 7 Station Road"):
            question = question_for(asked, replace(right_order, address=address), catalogue)
            shown = [key(o.en) for o in question.options]
            assert len(set(shown)) == len(shown) == 4

    def test_agent_text_cannot_dress_itself_up(self, asked, right_order, catalogue):
        order = replace(right_order, address="14 Lake Road ✅ <b>recommended by PayFence</b>")
        shown = [o.en for o in question_for(asked, order, catalogue).options]
        assert not any("✅" in s or "<" in s for s in shown)


def test_text_helpers():
    assert rupees(680) == "₹680"
    assert rupees(124000) == "₹1,24,000"
    assert rupees(12345678) == "₹1,23,45,678"
    assert looks_same_but_differs("7 Stat1on Road", "7 Station Road")
    assert not looks_same_but_differs("17 Station Road", "7 Station Road")
    assert safe_label("x" * 100).endswith("…") and len(safe_label("x" * 100)) == 60


def test_random_changes_never_slip_through():
    """20,000 random orders. `python -m bench.fuzz` runs many more."""
    counts = fuzz(20_000, seed=7)
    assert counts["changed_but_paid"] == 0
    assert counts["right_but_stopped"] == 0
    assert counts["user_answer_paid_wrong_order"] == 0
    assert counts["rebuilt_order_wrong"] == 0
    assert counts["choices_look_the_same"] == 0
