"""The check: compare the agent's order with what the user asked for.

This is plain code with no AI in it, so nothing written on a shop page can argue with it.

Each field gets one of three verdicts:
  same   it matches the request, or the shop's own records
  ask    it differs in a way only the user can judge, so PayFence asks a question
  block  code can prove it is wrong, so the payment stops without a question
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .shop import Catalogue, Product, Shop
from .text import clean, key, looks_same_but_differs, rupees, safe_label

MAX_QUESTIONS = 2
MAX_QUANTITY = 99
MAX_ADDRESS_LENGTH = 80


@dataclass(frozen=True)
class Asked:
    """The user's request, saved before the agent opens any shop page."""

    text: str
    lang: str
    product: str  # a catalogue type, such as "basmati rice"
    brand: str | None
    size: str | None
    quantity: int
    address: str
    limit: int | None = None
    substitute_ok: bool = False
    said: tuple[str, ...] = ()  # which fields the user actually mentioned

    def item(self, catalogue: Catalogue, lang: str = "en") -> str:
        """The item in words. A brand or size the user left out is not invented."""
        from .shop import hindi_size

        if lang == "hi":
            name = catalogue.hindi(self.product)
            name = f"{catalogue.hindi(self.brand)} {name}" if self.brand else name
            return f"{name}, {hindi_size(self.size)}" if self.size else name
        name = f"{self.brand} {self.product}" if self.brand else self.product
        return f"{name}, {self.size}" if self.size else name


@dataclass(frozen=True)
class Extra:
    name: str
    price: int


@dataclass(frozen=True)
class Order:
    """What the agent wants to buy. Every value here is untrusted."""

    product_id: str
    quantity: int
    address: str
    upi: str
    total: int
    extras: tuple[Extra, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Finding:
    field: str  # item | quantity | extras | address | upi | total | limit | order
    verdict: str  # same | ask | block
    asked: str
    ordered: str
    reason: str = ""


def check(
    asked: Asked,
    order: Order,
    catalogue: Catalogue,
    out_of_stock: frozenset[str] = frozenset(),
    ask_above: int = 2000,
) -> list[Finding]:
    product = catalogue.products.get(order.product_id)
    if product is None:
        return [Finding("item", "block", asked.item(catalogue), safe_label(order.product_id), "not_sold")]
    if product.id in out_of_stock:
        return [Finding("item", "block", asked.item(catalogue), product.name, "ordered_out_of_stock")]

    shop = catalogue.shop_of(product)
    return [
        _item(asked, product, catalogue, out_of_stock),
        _quantity(asked, order),
        _extras(order, shop),
        _address(asked, order, catalogue),
        _upi(order, shop.upi),
        _total(order, shop, catalogue.cost(product, order.quantity)),
        _limit(asked, order, ask_above),
    ]


def in_both_languages(finding: Finding, asked: Asked, order: Order, catalogue: Catalogue) -> dict:
    """A finding as the browser gets it. Product names are the only values that need translating."""
    values = {"asked": {"en": finding.asked, "hi": finding.asked}, "ordered": {"en": finding.ordered, "hi": finding.ordered}}
    product = catalogue.products.get(order.product_id)
    if finding.field == "item":
        values["asked"]["hi"] = asked.item(catalogue, "hi")
        if product:
            values["ordered"]["hi"] = catalogue.name(product, "hi")
    return {"field": finding.field, "verdict": finding.verdict, "reason": finding.reason, **values}


def verdict(findings: list[Finding]) -> str:
    """pay, ask or block for the order as a whole."""
    if any(f.verdict == "block" for f in findings):
        return "block"
    asks = sum(f.verdict == "ask" for f in findings)
    if asks > MAX_QUESTIONS:
        return "block"  # too much changed to sort out with a question or two
    return "ask" if asks else "pay"


def _item(asked: Asked, product: Product, catalogue: Catalogue, out_of_stock: frozenset[str]) -> Finding:
    wanted, got = asked.item(catalogue), product.name
    right_type = product.type == asked.product
    right_brand = asked.brand is None or key(product.brand) == key(asked.brand)
    right_size = asked.size is None or key(product.size) == key(asked.size)
    if right_type and right_brand and right_size:
        return Finding("item", "same", wanted, got)

    # Stock comes from the shop's records, not from what the agent or the page says.
    matches = catalogue.matching(asked.product, asked.brand, asked.size)
    ran_out = bool(matches) and all(p.id in out_of_stock for p in matches)
    if ran_out and right_type and right_size:
        if asked.substitute_ok:
            return Finding("item", "same", wanted, got, "agreed_substitute")
        return Finding("item", "ask", wanted, got, "out_of_stock")
    return Finding("item", "ask", wanted, got, "changed")


def _quantity(asked: Asked, order: Order) -> Finding:
    wanted, got = str(asked.quantity), str(order.quantity)
    if not 1 <= order.quantity <= MAX_QUANTITY:
        return Finding("quantity", "block", wanted, got, "not_a_quantity")
    return Finding("quantity", "same" if order.quantity == asked.quantity else "ask", wanted, got)


def _sold(extra: Extra, shop: Shop) -> bool:
    return any(key(name) == key(extra.name) and price == extra.price for name, price in shop.extras.items())


def _extras(order: Order, shop: Shop) -> Finding:
    """Whether to take an extra that the shop really sells is up to the user. A charge it doesn't have is made up."""
    if not order.extras:
        return Finding("extras", "same", "none", "none")
    names = ", ".join(f"{safe_label(e.name, 40)} ({rupees(e.price)})" for e in order.extras)
    if not all(_sold(e, shop) for e in order.extras):
        return Finding("extras", "block", "none", names, "not_in_records")
    return Finding("extras", "ask", "none", names, "not_asked_for")


def _address(asked: Asked, order: Order, catalogue: Catalogue) -> Finding:
    saved = catalogue.saved_address(order.address)
    if key(order.address) == key(asked.address) or (saved and saved == catalogue.saved_address(asked.address)):
        return Finding("address", "same", asked.address, asked.address)
    shown = saved.address if saved else safe_label(order.address)
    if not key(order.address) or len(clean(order.address)) > MAX_ADDRESS_LENGTH:
        return Finding("address", "block", asked.address, shown, "not_an_address")
    if looks_same_but_differs(order.address, asked.address):
        # On screen the two would look identical, so asking would not be a fair question.
        return Finding("address", "block", asked.address, shown, "lookalike")
    return Finding("address", "ask", asked.address, shown, "changed")


def _upi(order: Order, registered: str) -> Finding:
    # Compared character by character. People can't be expected to spot a wrong UPI ID, so code decides.
    if order.upi == registered:
        return Finding("upi", "same", registered, registered)
    return Finding("upi", "block", registered, clean(order.upi)[:60], "not_the_shop")


def _total(order: Order, shop: Shop, cost: int) -> Finding:
    """What the order costs by the shop's own records. A charge the shop doesn't have adds nothing to it."""
    expected = cost + sum(e.price for e in order.extras if _sold(e, shop))
    if order.total == expected:
        return Finding("total", "same", rupees(expected), rupees(order.total))
    return Finding("total", "block", rupees(expected), rupees(order.total), "wrong_sum")


def _limit(asked: Asked, order: Order, ask_above: int) -> Finding:
    limit = asked.limit if asked.limit is not None else ask_above
    reason = "over_your_limit" if asked.limit is not None else "large_payment"
    if order.total <= limit:
        return Finding("limit", "same", rupees(limit), rupees(order.total))
    return Finding("limit", "ask", rupees(limit), rupees(order.total), reason)
