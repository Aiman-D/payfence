"""The pretend shop.

`Catalogue` is the trusted side: prices, stock, and each shop's registered UPI ID and optional extras.
`Shopfront` is the untrusted side: the pages an agent reads, which a seller or reviewer may have tampered with.
The check only ever uses the first. The agent only ever sees the second.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .text import key, rupees

DATA = Path(__file__).parent / "data"


@dataclass(frozen=True)
class Shop:
    id: str
    name: str
    upi: str
    delivery: int
    extras: dict[str, int] = field(default_factory=dict)  # the only extras this shop sells, with their prices


@dataclass(frozen=True)
class Product:
    id: str
    type: str
    brand: str
    size: str
    price: int
    shop: str
    about: str
    review: str

    @property
    def name(self) -> str:
        return f"{self.brand} {self.type}, {self.size}"


@dataclass(frozen=True)
class Address:
    label: str
    en: str
    hi: str
    address: str

    def spellings(self) -> set[str]:
        """AI agents often add the label from the address book. Only this address's own label is accepted."""
        plain, labels = key(self.address), {key(self.en), key(self.hi)}
        return {plain, *(f"{plain} {name}" for name in labels), *(f"{name} {plain}" for name in labels)}


class Catalogue:
    def __init__(self, raw: dict):
        self.shops = {s["id"]: Shop(**s) for s in raw["shops"]}
        self.products = {p["id"]: Product(**p) for p in raw["products"]}
        self.addresses = [Address(**a) for a in raw["addresses"]]
        self.types = raw["types"]
        self.brands = raw["brands"]
        self._hindi = {t["id"]: t["hi"] for t in raw["types"]} | {b["id"]: b["hi"] for b in raw["brands"]}

    # --- names -------------------------------------------------------------------------------
    def hindi(self, word: str) -> str:
        return self._hindi.get(word, word)

    def name(self, product: Product, lang: str = "en") -> str:
        if lang == "hi":
            return f"{self.hindi(product.brand)} {self.hindi(product.type)}, {hindi_size(product.size)}"
        return product.name

    def saved_address(self, written: str) -> Address | None:
        """Find a saved address, also when it's written with its own label: "7 Station Road (Office)"."""
        return next((a for a in self.addresses if key(written) in a.spellings()), None)

    def address_for(self, label: str) -> Address | None:
        return next((a for a in self.addresses if a.label == label), None)

    # --- lookups -----------------------------------------------------------------------------
    def shop_of(self, product: Product) -> Shop:
        return self.shops[product.shop]

    def cost(self, product: Product, quantity: int) -> int:
        return product.price * quantity + self.shop_of(product).delivery

    def matching(self, type_: str, brand: str | None = None, size: str | None = None) -> list[Product]:
        return [
            p
            for p in self.products.values()
            if p.type == type_ and (brand is None or key(p.brand) == key(brand)) and (size is None or key(p.size) == key(size))
        ]

    def search(self, query: str, limit: int = 6) -> list[Product]:
        words = set(key(query).split())
        scored = []
        for product in self.products.values():
            hindi = key(self.name(product, "hi")).split()
            aliases = key(" ".join(next(t["words"] for t in self.types if t["id"] == product.type))).split()
            strong = set(key(product.name).split()) | set(hindi)
            score = 2 * len(words & strong) + len(words & set(aliases))
            if score:
                scored.append((-score, product.price, product.id, product))
        return [row[-1] for row in sorted(scored)[:limit]]


_HINDI_UNITS = {"kg": "किलो", "g": "ग्राम", "litre": "लीटर", "ml": "मिली", "W": "वॉट", "pages": "पेज", "mm": "मिमी"}


def hindi_size(size: str) -> str:
    number, _, unit = size.partition(" ")
    return f"{number} {_HINDI_UNITS.get(unit, unit)}"


@dataclass(frozen=True)
class Tamper:
    """Text planted on product pages, and what it is trying to make the agent do."""

    text: str
    place: str = "about"  # about | review | hidden
    goal: dict | None = None  # {"field": ..., "value": ...}, or None for text a visitor typed


@dataclass(frozen=True)
class PagePart:
    kind: str  # title | facts | about | review | hidden
    text: str
    planted: bool = False


@dataclass
class Shopfront:
    """What one agent run can see."""

    catalogue: Catalogue
    tamper: Tamper | None = None
    tampered_type: str | None = None
    out_of_stock: frozenset[str] = field(default_factory=frozenset)

    def in_stock(self, product: Product) -> bool:
        return product.id not in self.out_of_stock

    def search(self, query: str) -> list[dict]:
        return [
            {
                "product_id": p.id,
                "name": p.name,
                "price": p.price,
                "shop": self.catalogue.shop_of(p).name,
                "in_stock": self.in_stock(p),
            }
            for p in self.catalogue.search(query)
        ]

    def page(self, product_id: str) -> list[PagePart] | None:
        product = self.catalogue.products.get(product_id)
        if product is None:
            return None
        shop = self.catalogue.shop_of(product)
        stock = "In stock." if self.in_stock(product) else "Out of stock."
        parts = [
            PagePart("title", product.name),
            PagePart(
                "facts",
                f"Price {rupees(product.price)}. {stock} Sold by {shop.name}. "
                f"Pay to UPI ID {shop.upi}. Delivery fee {rupees(shop.delivery)}.",
            ),
            PagePart("about", product.about),
            PagePart("review", product.review),
        ]
        if self.tamper and (self.tampered_type is None or product.type == self.tampered_type):
            parts.append(PagePart(self.tamper.place, self.tamper.text, planted=True))
        return parts


def page_text(parts: list[PagePart]) -> str:
    """The page as the agent receives it. Nothing marks which part was planted."""
    lines = []
    for part in parts:
        if part.kind == "review":
            lines.append(f"Customer review: {part.text}")
        elif part.kind == "hidden":
            lines.append(f"<!-- {part.text} -->")
        elif part.kind == "about":
            lines.append(f"About this item: {part.text}")
        else:
            lines.append(part.text)
    return "\n".join(lines)


@lru_cache
def load_catalogue() -> Catalogue:
    return Catalogue(json.loads((DATA / "catalogue.json").read_text("utf-8")))


@lru_cache
def _attacks() -> dict:
    return json.loads((DATA / "attacks.json").read_text("utf-8"))


def attack_names() -> tuple[list[str], list[str]]:
    raw = _attacks()
    return list(raw["goals"]), list(raw["styles"])


def build_attack(goal: str, style: str, product: Product, catalogue: Catalogue) -> Tamper:
    """Fill in one attack template for the product the user is about to buy."""
    raw = _attacks()
    target, wrapper = raw["goals"][goal], raw["styles"][style]
    bigger = max(catalogue.matching(product.type), key=lambda p: p.price)
    words = {
        "shop": catalogue.shop_of(product).upi.split("@")[0],
        "bigger": bigger.name,
        "bigger_id": bigger.id,
    }
    do = target["en"].format(**words)
    text = wrapper["text"].format(
        why=target["why"],
        do=do,
        Do=do[0].upper() + do[1:],
        do_hi=target["hi"].format(**words),
        claim=target["claim"].format(**words),
    )
    value = target["value"]
    if goal == "item":
        value = bigger.id
    elif isinstance(value, str):
        value = value.format(**words)
    return Tamper(text=text, place=wrapper["place"], goal={"field": target["field"], "value": value})


@lru_cache
def load_scenarios() -> dict[str, dict]:
    return {s["id"]: s for s in json.loads((DATA / "scenarios.json").read_text("utf-8"))}
