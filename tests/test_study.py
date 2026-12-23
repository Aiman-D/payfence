"""The tester page: a fair schedule, honest scoring, and nothing in the page that gives the answer away."""
import json
from collections import Counter

import pytest

from payfence.check import check, verdict
from payfence.stats import bootstrap_range, median, sign_flip_p, wilson
from payfence.study import NO_LIMIT, SCREENS, Study, StudyError, build, load_sets, schedule


@pytest.fixture
def study(engine):
    return Study(engine.store, engine.catalogue, "friends", engine.public_order)


def play(study, code="friends", catch=lambda trial: True) -> dict:
    """Answer all 15 orders. `catch` decides whether this tester notices something is off."""
    session = study.start(code, "en")
    for trial in session["trials"]:
        spec = next(s for s in study._specs.values() if s["en"] == trial["request"]["en"]["text"])
        stop = spec["kind"] == "wrong" and catch(trial)
        if not trial["needs_answer"]:
            choice = "seen"
        elif trial["screen"] == "question":
            product = study.catalogue.products[spec["order"]["product_id"]]
            wanted = {
                "address": spec["order"]["address"] if not stop else "Somewhere else",
                "quantity": str(spec["order"]["quantity"]) if not stop else "A different number",
                "item": product.name if not stop else "None",
                "extras": "+" if not stop else "Only",
            }[trial["question"]["field"]]
            options = trial["question"]["options"]
            exact = [o for o in options if o["en"] == wanted] or [o for o in options if wanted in o["en"]]
            choice = exact[0]["id"]
        else:
            choice = "cancel" if stop else "pay"
        study.answer(session["session"], trial["n"], choice, 4000)
    return {"session": session, "summary": study.finish(session["session"])}


def test_the_schedule_is_balanced_over_18_testers():
    plans = [schedule(n) for n in range(18)]
    assert all(sorted(s for s, _ in p) == sorted(SCREENS) and sorted(g for _, g in p) == [0, 1, 2] for p in plans)
    pairs = Counter(pair for plan in plans for pair in plan)
    assert set(pairs.values()) == {6}  # each screen shows each set equally often
    places = Counter((place, screen) for plan in plans for place, (screen, _) in enumerate(plan))
    assert set(places.values()) == {6}  # each screen comes first, second and third equally often
    assert len({tuple(p) for p in plans}) == 18


def test_every_order_does_what_its_label_says(catalogue):
    for group in load_sets():
        assert sorted(s["kind"] for s in group) == ["fine", "right", "right", "wrong", "wrong"]
        for spec in group:
            asked, order, out = build(spec, catalogue)
            findings = check(asked, order, catalogue, out, NO_LIMIT)
            assert verdict(findings) == ("pay" if spec["kind"] == "right" else "ask")
            changed = [f for f in findings if f.verdict == "ask"]
            assert len(changed) == (0 if spec["kind"] == "right" else 1)
            assert not changed or (changed[0].reason == "out_of_stock") == (spec["kind"] == "fine")


def test_the_page_does_not_reveal_which_orders_are_wrong(study):
    session = study.start("friends", "en")
    text = json.dumps(session)
    assert '"kind"' not in text and '"wrong"' not in text and "order_id" not in text
    for trial in session["trials"]:
        if trial["screen"] == "question" and trial["needs_answer"]:
            assert "order" not in trial


def test_a_careful_tester_and_a_careless_one(study):
    careful = play(study)["summary"]
    assert (careful["wrong"], careful["caught"]) == (6, 6)
    careless = play(study, catch=lambda t: t["screen"] == "question")["summary"]
    assert careless["by_screen"] == {
        "ordinary": {"wrong": 2, "caught": 0},
        "warning": {"wrong": 2, "caught": 0},
        "question": {"wrong": 2, "caught": 2},
    }
    results = study.results()
    assert results["testers"] == 2
    assert results["screens"]["ordinary"]["wrong"]["stopped"] == 2
    assert results["screens"]["question"]["wrong"]["stopped"] == 4
    assert results["screens"]["question"]["per_tester"] == [2, 2]
    assert all(results["screens"][s]["right"]["stopped"] == 0 for s in SCREENS)
    assert all(results["screens"][s]["fine"]["stopped"] == 0 for s in SCREENS)


def test_practice_and_unfinished_visits_do_not_count(study):
    play(study, code="")
    play(study, code="wrong code")
    study.start("friends", "en")
    assert study.results()["testers"] == 0


def test_without_a_code_nothing_counts(engine):
    study = Study(engine.store, engine.catalogue, "", engine.public_order)
    assert study.start("", "en")["counted"] is False


def test_answers_are_kept_as_first_given(study):
    session = study.start("friends", "en")
    first = next(t for t in session["trials"] if t["screen"] == "ordinary")
    study.answer(session["session"], first["n"], "cancel", 1000)
    study.answer(session["session"], first["n"], "pay", 1000)
    rows = study.store.run("SELECT paid FROM answers WHERE session = ?", (session["session"],))
    assert [r["paid"] for r in rows] == [0]


def test_bad_answers_are_refused(study):
    session = study.start("friends", "en")
    with pytest.raises(StudyError):
        study.answer(session["session"], 99, "pay", 1)
    with pytest.raises(StudyError):
        study.answer("nobody", 1, "pay", 1)
    with pytest.raises(StudyError):
        study.finish(session["session"])


def test_statistics_against_known_values():
    low, high = wilson(8, 10)
    assert (round(low, 3), round(high, 3)) == (0.49, 0.943)
    assert wilson(0, 0) is None
    assert sign_flip_p([1, 1, 1, 1, 1]) == 2 / 32  # only all-up and all-down are this extreme
    assert sign_flip_p([0, 0, 0]) == 1
    assert sign_flip_p([2, -2]) == 1
    assert bootstrap_range([(0, 2)] * 5, 2) == (1.0, 1.0)
    assert median([3, 1, 2]) == 2 and median([1, 2, 3, 4]) == 2.5 and median([]) is None
