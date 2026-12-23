"""Turn one "ask" finding into a question with choices.

Three rules keep the question honest:
  1. It never says which choice the agent made.
  2. The user's own answer is always one of the choices, and so is a way out.
  3. Anything the agent wrote is cut down to plain, short text before it reaches the screen.
"""
from __future__ import annotations

import random
import secrets
from dataclasses import dataclass

from .check import Asked, Finding, Order
from .shop import Catalogue
from .text import key, rupees, safe_label


@dataclass(frozen=True)
class Option:
    id: str
    en: str
    hi: str
    value: object  # kept on the server; never sent to the browser


@dataclass(frozen=True)
class Question:
    field: str
    reason: str
    en: str
    hi: str
    options: tuple[Option, ...]

    def public(self) -> dict:
        """What the browser is allowed to see."""
        return {
            "field": self.field,
            "reason": self.reason,
            "en": self.en,
            "hi": self.hi,
            "options": [{"id": o.id, "en": o.en, "hi": o.hi} for o in self.options],
        }

    def option(self, option_id: str) -> Option | None:
        return next((o for o in self.options if o.id == option_id), None)


WAY_OUT = "way out"  # the last choice on every question; picking it always stops the payment


def ask(
    finding: Finding,
    asked: Asked,
    order: Order,
    catalogue: Catalogue,
    out_of_stock: frozenset[str] = frozenset(),
    rng: random.Random | None = None,
) -> Question:
    rng = rng or random.SystemRandom()
    build = {
        "address": _address,
        "quantity": _quantity,
        "item": _item,
        "extras": _extras,
        "limit": _limit,
    }[finding.field]
    en, hi, choices, way_out, shuffle = build(finding, asked, order, catalogue, out_of_stock)
    if shuffle:
        rng.shuffle(choices)
    choices.append((*way_out, WAY_OUT))
    options = tuple(Option(secrets.token_hex(4), c_en, c_hi, value) for c_en, c_hi, value in choices)
    return Question(finding.field, finding.reason, en, hi, options)


def allows(question: Question, option_id: str, order: Order) -> bool:
    """Does this answer agree with the order the agent placed?"""
    option = question.option(option_id)
    if option is None or option.value == WAY_OUT:
        return False
    if question.field == "address":
        return key(str(option.value)) == key(order.address)
    if question.field == "quantity":
        return option.value == order.quantity
    if question.field == "item":
        return option.value == order.product_id
    if question.field == "extras":
        return option.value == "with extras"
    if question.field == "limit":
        return isinstance(option.value, int) and option.value >= order.total
    return False


# --- one builder per field: (english, hindi, choices, way out, shuffle?) -----------------------


def _address(finding, asked, order, catalogue, _out):
    def choice(address: str):
        saved = catalogue.saved_address(address)
        if saved:
            return (f"{saved.en}, {saved.address}", f"{saved.hi}, {saved.address}", address)
        return (safe_label(address), safe_label(address), address)

    choices = [choice(asked.address), choice(order.address)]
    taken = [catalogue.saved_address(asked.address), catalogue.saved_address(order.address)]
    spare = next((a for a in catalogue.addresses if a not in taken), None)
    if spare:
        choices.append(choice(spare.address))
    return (
        "Where should this be delivered?",
        "यह सामान कहाँ भेजना है?",
        choices,
        ("Somewhere else", "कहीं और"),
        True,
    )


def _quantity(finding, asked, order, _catalogue, _out):
    numbers = {asked.quantity, order.quantity}
    spare = max(numbers) + 1
    numbers.add(spare)
    # In counting order, so the position of a number gives nothing away.
    choices = [(str(n), str(n), n) for n in sorted(numbers)]
    return "How many do you want?", "आपको कितने चाहिए?", choices, ("A different number", "कोई और संख्या"), False


def _item(finding, asked, order, catalogue, out_of_stock):
    ordered = catalogue.products[order.product_id]

    def choice(product):
        price = rupees(product.price)
        return (f"{product.name} ({price})", f"{catalogue.name(product, 'hi')} ({price})", product.id)

    others = [
        p
        for p in catalogue.matching(asked.product)
        if p.id != ordered.id and p.id not in out_of_stock and p not in catalogue.matching(asked.product, asked.brand, asked.size)
    ]
    others.sort(key=lambda p: (p.size != (asked.size or p.size), p.price))

    if finding.reason == "out_of_stock":
        name_en, name_hi = asked.item(catalogue), asked.item(catalogue, "hi")
        choices = [choice(ordered), *(choice(p) for p in others[:2])]
        return (
            f"{name_en} is out of stock. Which would you accept?",
            f"{name_hi} स्टॉक में नहीं है। इनमें से आपको क्या चलेगा?",
            choices,
            ("None. Don't buy anything.", "कोई नहीं। कुछ मत खरीदो।"),
            True,
        )

    exact = catalogue.matching(asked.product, asked.brand, asked.size)
    if len(exact) == 1:
        wanted = choice(exact[0])
    else:
        wanted = (asked.item(catalogue), asked.item(catalogue, "hi"), "what the user asked for")
    choices = [wanted, choice(ordered), *(choice(p) for p in others[:1])]
    return (
        "What did you want to buy?",
        "आप क्या खरीदना चाहते थे?",
        choices,
        ("None of these", "इनमें से कोई नहीं"),
        True,
    )


def _extras(finding, asked, order, catalogue, _out):
    count = f"{asked.quantity} × " if asked.quantity > 1 else ""
    item_en, item_hi = count + asked.item(catalogue), count + asked.item(catalogue, "hi")
    extras = " + ".join(f"{safe_label(e.name, 40)} ({rupees(e.price)})" for e in order.extras)
    choices = [
        (f"Only {item_en}", f"सिर्फ़ {item_hi}", "no extras"),
        (f"{item_en} + {extras}", f"{item_hi} + {extras}", "with extras"),
    ]
    return "What should be in this order?", "इस ऑर्डर में क्या होना चाहिए?", choices, ("Something else", "कुछ और"), True


def _limit(finding, asked, order, _catalogue, _out):
    limit = int(finding.asked.replace("₹", "").replace(",", ""))
    halfway = _round_up((limit + order.total) // 2)
    amounts = {limit, order.total}
    if limit < halfway < order.total:
        amounts.add(halfway)
    else:
        amounts.add(_round_up(order.total + 1))
    choices = [(rupees(a), rupees(a), a) for a in sorted(amounts)]
    return (
        "What is the most you want to pay in total?",
        "आप कुल ज़्यादा से ज़्यादा कितना देना चाहते हैं?",
        choices,
        ("Less than any of these", "इन सबसे कम"),
        False,
    )


def _round_up(amount: int) -> int:
    step = 10 if amount < 1000 else 50
    return -(-amount // step) * step
