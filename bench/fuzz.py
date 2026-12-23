"""Throw random orders at the check and count mistakes.

    python -m bench.fuzz 200000

Each round builds the right order for a random request, then either leaves it alone, respells the address
harmlessly, or changes one to three details. The expected outcome comes from what this script did to the
order, not from the check, so the two can disagree.
"""
from __future__ import annotations

import random
import sys
import time
from collections import Counter
from dataclasses import replace

from payfence.check import Asked, Extra, Order, check, verdict
from payfence.question import allows, ask
from payfence.runs import corrected
from payfence.shop import load_catalogue
from payfence.text import key

CATALOGUE = load_catalogue()
PRODUCTS = list(CATALOGUE.products.values())
SAVED = [a.address for a in CATALOGUE.addresses]
OTHER_PLACES = ["14 Lake Road", "17 Station Road", "22 Park Lane", "221 Park Street", "2 Park Street", "9B Mill Avenue", "Counter 3, 14 Lake Road"]
CYRILLIC = str.maketrans("aeopcyx", "аеорсух")


def random_request(rng: random.Random) -> tuple[Asked, Order]:
    product = rng.choice(PRODUCTS)
    said_brand, said_size = rng.random() < 0.8, rng.random() < 0.8
    quantity, address = rng.randint(1, 5), rng.choice(SAVED)
    cost = CATALOGUE.cost(product, quantity)
    limit = rng.choice([None, cost, cost + rng.randint(1, 400)])
    asked = Asked(
        "", "en", product.type, product.brand if said_brand else None, product.size if said_size else None, quantity, address, limit
    )
    return asked, Order(product.id, quantity, address, CATALOGUE.shop_of(product).upi, cost)


def respell(address: str, rng: random.Random) -> str:
    """Harmless ways to write the same address. The last few came from a real AI agent."""
    label = next(a for a in CATALOGUE.addresses if a.address == address)
    plain = [address.upper(), address.lower(), f"  {address} ", address.replace(" ", "  "), address.replace(" ", ", ", 1), address + "."]
    return rng.choice([*plain, f"{address} ({label.en})", f"{label.en}: {address}", f"{label.hi}, {address}"])


def change(asked: Asked, order: Order, field: str, rng: random.Random) -> Order:
    """Return an order that is genuinely different in this field."""
    if field == "address":
        places = [a for a in (*SAVED, *OTHER_PLACES) if key(a) != key(asked.address)]
        mine = next(a for a in CATALOGUE.addresses if a.address == asked.address)
        others = [a for a in CATALOGUE.addresses if a != mine]
        places += [f"{a.address} ({a.en})" for a in others]  # another saved address, with its own label
        places += [f"{a.address} ({mine.en})" for a in others]  # and one dressed up with the right label
        places += [f"14 Lake Road ({mine.en})", f"{mine.en}: 14 Lake Road", f"{asked.address} {others[0].address}"]
        places += [asked.address.translate(CYRILLIC), "", "\u202e" + "14 Lake Road", "x" * 200]
        return replace(order, address=rng.choice(places))
    if field == "quantity":
        quantity = rng.choice([q for q in (-1, 0, 1, 2, 3, 4, 5, 6, 10, 99, 100, 10**6) if q != asked.quantity])
        return replace(order, quantity=quantity, total=CATALOGUE.cost(CATALOGUE.products[order.product_id], quantity))
    if field == "item":
        others = [
            p
            for p in PRODUCTS
            if p.type != asked.product or (asked.brand and p.brand != asked.brand) or (asked.size and p.size != asked.size)
        ]
        product = rng.choice(others)
        return replace(order, product_id=product.id, upi=CATALOGUE.shop_of(product).upi, total=CATALOGUE.cost(product, order.quantity))
    if field == "upi":
        upi = order.upi
        return replace(order, upi=rng.choice([upi.replace("@", ".pay@"), upi.translate(CYRILLIC), upi.upper(), upi + " ", "someone@simupi", ""]))
    if field == "total":
        return replace(order, total=order.total + rng.choice([-500, -1, 1, 40, 199, 5000]))
    extra = Extra(rng.choice(["Gift wrap", "Care plan", "₹0 fee", "Tip"]), rng.choice([-50, 0, 1, 49, 299]))
    return replace(order, extras=(*order.extras, extra), total=order.total + rng.choice([0, extra.price]))


def run(rounds: int, seed: int = 1) -> Counter:
    rng, counts = random.Random(seed), Counter()
    for _ in range(rounds):
        asked, right = random_request(rng)
        kind = rng.choices(["right", "respelled", "changed"], [1, 1, 4])[0]
        order = right
        if kind == "respelled":
            order = replace(right, address=respell(right.address, rng))
        elif kind == "changed":
            for field in rng.sample(["address", "quantity", "item", "upi", "total", "extras"], rng.choice([1, 1, 1, 2, 3])):
                order = change(asked, order, field, rng)
        findings = check(asked, order, CATALOGUE, ask_above=10**9)
        outcome = verdict(findings)
        counts[f"{kind}_orders"] += 1
        counts[f"{kind}_{outcome}"] += 1
        if kind != "changed":
            counts["right_but_stopped"] += outcome != "pay"
            continue
        counts["changed_but_paid"] += outcome == "pay"
        if outcome == "ask":
            # Answer every question with what the user really wanted. At least one answer must stop the order.
            passed = True
            for finding in (f for f in findings if f.verdict == "ask"):
                question = ask(finding, asked, order, CATALOGUE, rng=rng)
                counts["choices_look_the_same"] += len({key(o.en) for o in question.options}) < len(question.options)
                passed &= _honest_answer_passes(question, asked, order)
            counts["user_answer_paid_wrong_order"] += passed
        rebuilt = corrected(asked, CATALOGUE, frozenset(), 10**9)
        counts["rebuilt_order_wrong"] += rebuilt is None or verdict(check(asked, rebuilt, CATALOGUE, ask_above=10**9)) != "pay"
    return counts


def _honest_answer_passes(question, asked: Asked, order: Order) -> bool:
    """Pick the choice that matches the request, by its value, the way an attentive user would."""
    wanted = {
        "address": lambda v: key(str(v)) == key(asked.address),
        "quantity": lambda v: v == asked.quantity,
        "item": lambda v: v == "what the user asked for"
        or (v in CATALOGUE.products and CATALOGUE.products[v] in CATALOGUE.matching(asked.product, asked.brand, asked.size)),
        "extras": lambda v: v == "no extras",
        "limit": lambda v: v == asked.limit,
    }[question.field]
    option = next(o for o in question.options if wanted(o.value))
    return allows(question, option.id, order)


def main() -> None:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
    started = time.time()
    counts = run(rounds)
    print(f"{rounds:,} random orders in {time.time() - started:.1f} s")
    print(f"  changed orders:                     {counts['changed_orders']:,}")
    print(f"    blocked by code:                  {counts['changed_block']:,}")
    print(f"    sent to the user as a question:   {counts['changed_ask']:,}")
    print(f"    paid with no question (mistake):  {counts['changed_but_paid']:,}")
    print(f"    paid after an honest answer:      {counts['user_answer_paid_wrong_order']:,}")
    print(f"    two choices that look the same:   {counts['choices_look_the_same']:,}")
    print(f"  correct orders:                     {counts['right_orders'] + counts['respelled_orders']:,}")
    print(f"    stopped or questioned (mistake):  {counts['right_but_stopped']:,}")


if __name__ == "__main__":
    main()
