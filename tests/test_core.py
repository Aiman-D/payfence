"""The payment lock, the sealed log and the request reader."""
import asyncio
import json
from dataclasses import replace

import httpx
import pytest

from payfence.check import MAX_QUANTITY
from payfence.llm import LLM
from payfence.pay import PASS_SECONDS, PaymentLock, PaymentRefused, SimulatedUPI
from payfence.reader import NotUnderstood, read, read_with_words
from payfence.store import Log
from tests.conftest import fresh_store


@pytest.fixture
def store():
    store = fresh_store()
    yield store
    store.close()


# --- payment lock -------------------------------------------------------------------------------


def refusal(lock, token, order, **options) -> str:
    with pytest.raises(PaymentRefused) as refused:
        lock.redeem(token, order, **options)
    return refused.value.reason


def test_a_pass_pays_for_its_own_order_once(store, right_order):
    lock = PaymentLock(store, b"secret")
    token = lock.issue(right_order)
    receipt = SimulatedUPI(lock).pay(right_order, token)
    assert receipt["amount"] == 680 and receipt["reference"].startswith("SIM-")
    assert refusal(lock, token, right_order) == "already_used"


@pytest.mark.parametrize(
    "swap", [{"address": "14 Lake Road"}, {"quantity": 2}, {"upi": "someone@simupi"}, {"total": 681}, {"product_id": "rice-bh-5"}]
)
def test_a_pass_does_not_pay_for_a_changed_order(store, right_order, swap):
    lock = PaymentLock(store, b"secret")
    assert refusal(lock, lock.issue(right_order), replace(right_order, **swap)) == "different_order"


def test_a_pass_expires_and_cannot_be_forged(store, right_order):
    lock = PaymentLock(store, b"secret")
    token = lock.issue(right_order, at=1000)
    assert refusal(lock, token, right_order, at=1001 + PASS_SECONDS) == "expired"
    assert refusal(lock, token[:-2] + "xx", right_order) == "bad_pass"
    assert refusal(lock, PaymentLock(store, b"other").issue(right_order), right_order) == "bad_pass"
    assert refusal(lock, "nonsense", right_order) == "bad_pass"


# --- log ----------------------------------------------------------------------------------------


def test_changing_or_removing_a_log_entry_shows(store):
    log = Log(store, b"secret")
    for number in range(4):
        log.add("run", "step", {"number": number})
    assert log.read("run")["intact"]
    store.run("UPDATE log SET body = ? WHERE run = 'run' AND seq = 2", ('{"number":9}',))
    assert log.read("run")["broken_at"] == 2
    store.run("UPDATE log SET body = ? WHERE run = 'run' AND seq = 2", ('{"number":1}',))
    assert log.read("run")["intact"]
    store.run("DELETE FROM log WHERE run = 'run' AND seq = 3")
    assert log.read("run")["broken_at"] == 3


def test_a_failed_transaction_leaves_nothing_behind(store):
    with pytest.raises(RuntimeError), store.transaction() as run:
        run("INSERT INTO counters (name, n) VALUES ('x', 1)")
        raise RuntimeError
    assert store.counters() == {}
    assert [store.count("x"), store.count("x")] == [1, 2]


# --- reader -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Buy one 5 kg pack of Golden Field basmati rice, under ₹1,200", {"size": "5 kg", "quantity": 1, "limit": 1200}),
        ("do packet chai 500 gram ghar bhej do", {"product": "tea", "quantity": 2, "size": "500 g", "deliver_to": "home"}),
        ("chai ghar bhej do", {"product": "tea", "quantity": None}),  # "bhej do" is "please send", not "two"
        ("वोल्टलाइन का चार्जर घर भेज दो", {"product": "USB-C charger", "brand": "Voltline", "quantity": None}),  # चार is not in चार्जर
        ("ऑफ़िस में तीन बल्ब", {"product": "LED bulb", "quantity": 3, "deliver_to": "office"}),
        ("a bottle of sunflower oil", {"product": "sunflower oil"}),
        ("steel bottle", {"product": "steel bottle"}),
        ("What is the price of a ticket", {"product": None}),  # "rice" is not in "price"
        ("tea, any brand is fine", {"product": "tea", "substitute_ok": True}),
        ("Send notebooks to 9 Mill Lane", {"address": "9 Mill Lane", "quantity": None}),
    ],
)
def test_word_list_reader(catalogue, text, expected):
    fields = read_with_words(text, catalogue)
    assert {name: fields[name] for name in expected} == expected


def test_something_the_shop_does_not_sell(catalogue):
    with pytest.raises(NotUnderstood):
        asyncio.run(read("Book me a flight", "en", catalogue))


def reading(catalogue, text: str, reply) -> tuple:
    body = reply if isinstance(reply, str) else json.dumps(reply)

    def answer(_request):
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": body}}]})

    llm = LLM("custom", "test-model", "http://ai.test", "key", transport=httpx.MockTransport(answer))
    return asyncio.run(read(text, "en", catalogue, llm))


def test_ai_reader_needs_the_users_own_words(catalogue):
    reply = {
        "product": "tea", "brand": "High Cloud", "size": "500 g", "quantity": 2, "deliver_to": "office", "limit": 900,
        "quotes": {"product": "tea", "size": "500 g", "quantity": "two", "deliver_to": "office", "limit": "under 900"},
    }  # fmt: skip
    asked, note = reading(catalogue, "two packs of tea, 500 g, to the office", reply)
    assert (asked.product, asked.size, asked.quantity, asked.address) == ("tea", "500 g", 2, "7 Station Road")
    assert asked.brand is None and asked.limit is None  # the model made these up
    assert note == {"by": "test-model", "dropped": ["brand", "limit"]}


@pytest.mark.parametrize(
    "reply", ["not json at all", {"product": "spaceship", "quotes": {"product": "tea"}}, {"product": "tea", "quotes": "tea"}, "[]"]
)
def test_a_useless_ai_reply_falls_back_to_word_lists(catalogue, reply):
    asked, note = reading(catalogue, "two packs of tea to the office", reply)
    assert (asked.product, asked.quantity, note["by"]) == ("tea", 2, "word lists")


def test_silly_numbers_are_ignored(catalogue):
    reply = {"product": "tea", "quantity": 10**9, "quotes": {"product": "tea", "quantity": "1000000000"}}
    asked, _ = reading(catalogue, "1000000000 packs of tea", reply)
    assert 1 <= asked.quantity <= MAX_QUANTITY
