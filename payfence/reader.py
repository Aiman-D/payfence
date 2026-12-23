"""Read a shopping request and save its details, before the agent opens any shop page.

An AI model reads the request when one is set up, because people write in English, Hindi and a mix of both.
It has to quote the user's own words for every detail, and a detail whose quote isn't in the request is dropped.
Without a model, a word-list reader does the same job for simple requests.
"""
from __future__ import annotations

import re

from .check import MAX_QUANTITY, Asked
from .llm import LLM, LLMError, json_from
from .shop import Catalogue
from .text import clean, key

MAX_REQUEST_LENGTH = 300


class NotUnderstood(Exception):
    """The request doesn't name anything this shop sells."""


# --- the AI reader -----------------------------------------------------------------------------

PROMPT = """You turn one shopping request into fields. The request may be in English, Hindi, or Hindi written in English letters.

Reply with one JSON object and nothing else:
{{
  "product": one of {types}, or null,
  "brand": one of {brands}, or null,
  "size": the pack size, written as one of {sizes}, or null,
  "quantity": how many packs or pieces, as a number, or null if the request doesn't say,
  "deliver_to": "home", "office", "parents", or null,
  "address": a street address if the request spells one out, else null,
  "limit": the most the person will pay in rupees, as a number, or null,
  "substitute_ok": true only if the person says another brand is fine,
  "quotes": for every field above that is not null or false, the exact words in the request that say it
}}

Use only what the request says. Don't guess a brand, size, address or limit.
The pack size is not the quantity: "one 5 kg pack" has size "5 kg" and quantity 1.
In Hindi, "do" or "दो" after a verb ("bhej do", "भेज दो") means "please", not the number two.

Request: {request}"""


def prompt_for(text: str, catalogue: Catalogue) -> str:
    return PROMPT.format(
        types=[t["id"] for t in catalogue.types],
        brands=[b["id"] for b in catalogue.brands],
        sizes=sorted({p.size for p in catalogue.products.values()}),
        request=text,
    )


def fields_from_reply(reply: dict, text: str, catalogue: Catalogue) -> tuple[dict, list[str]]:
    """Keep only the details that are valid and backed by the user's own words."""
    quotes = reply.get("quotes") if isinstance(reply.get("quotes"), dict) else {}
    spoken = key(text)
    dropped: list[str] = []

    def backed(name: str) -> bool:
        quote = quotes.get(name)
        if isinstance(quote, str) and key(quote) and key(quote) in spoken:
            return True
        dropped.append(name)
        return False

    def choice(name: str, allowed: list[str]) -> str | None:
        value = reply.get(name)
        if not isinstance(value, str):
            return None
        match = next((a for a in allowed if key(a) == key(value)), None)
        return match if match and backed(name) else None

    def number(name: str, low: int, high: int) -> int | None:
        value = reply.get(name)
        if isinstance(value, str) and re.fullmatch(r"\d+(\.0+)?", value.strip()):
            value = float(value)
        if isinstance(value, bool) or not isinstance(value, int | float) or value != int(value):
            return None
        return int(value) if low <= value <= high and backed(name) else None

    address = reply.get("address")
    fields = {
        "product": choice("product", [t["id"] for t in catalogue.types]),
        "brand": choice("brand", [b["id"] for b in catalogue.brands]),
        "size": choice("size", sorted({p.size for p in catalogue.products.values()})),
        "quantity": number("quantity", 1, MAX_QUANTITY),
        "deliver_to": choice("deliver_to", [a.label for a in catalogue.addresses]),
        "address": clean(address) if isinstance(address, str) and key(address) and backed("address") else None,
        "limit": number("limit", 1, 10_000_000),
        "substitute_ok": reply.get("substitute_ok") is True and backed("substitute_ok"),
    }
    return fields, dropped


# --- the word-list reader ----------------------------------------------------------------------

_NUMBERS = {
    "one": 1, "single": 1, "two": 2, "couple": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "dozen": 12,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5, "chhe": 6, "saat": 7, "aath": 8, "das": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
}  # fmt: skip

_UNITS = {
    "kg": ("kilograms", "kilogram", "kilos", "kilo", "kgs", "kg", "किलोग्राम", "किलो", "किग्रा"),
    "g": ("grams", "gram", "gms", "gm", "g", "ग्राम"),
    "ml": ("millilitres", "ml", "मिली"),
    "litre": ("litres", "liters", "litre", "liter", "ltr", "l", "लीटर"),
    "W": ("watts", "watt", "w", "वॉट", "वाट"),
    "pages": ("pages", "page", "पेज", "पन्ने", "पन्नों"),
    "mm": ("mm",),
}

_PLACES = {
    "parents": ("parents", "parent", "mom", "mum", "mother", "dad", "father", "mummy", "papa", "maa", "माता पिता", "मम्मी", "पापा", "माँ", "मां"),
    "office": ("office", "work", "workplace", "daftar", "ऑफिस", "ऑफ़िस", "दफ्तर", "दफ़्तर", "कार्यालय"),
    "home": ("home", "house", "my place", "ghar", "घर"),
}  # fmt: skip

_SUBSTITUTE = (
    r"(any|another|other|different) brand (is |will be |would be )?(fine|ok|okay|good|do)",
    r"any brand",
    r"(koi bhi|doosra|dusra) brand",
    r"(कोई भी|दूसरा) ब्रांड",
)

_PACK_WORDS = r"(?:packs?|packets?|pkts?|units?|pieces?|pcs|bottles?|bags?|boxe?s?|nos?|पैकेट|पैक|पीस|बोतलें|बोतल|थैली|डिब्बे|डिब्बा)"
_NUMBER = r"(?:\d+|" + "|".join(sorted((re.escape(w) for w in _NUMBERS), key=len, reverse=True)) + ")"
_MONEY = r"(?:₹|rs\.?|inr|rupees?|rupaye|rupaiye|rupay|रुपये|रुपए|रु\.?)?"


# Hindi vowel signs aren't word characters to `re`, so \\b would find "चार" (four) inside "चार्जर" (charger).
_START, _END = r"(?<![\w\u0900-\u097f-])", r"(?![\w\u0900-\u097f-])"


_PHRASES = (
    (rf"{_START}half (?:a )?dozen{_END}", "6"),
    (rf"{_START}(?:half (?:a )?|aadha |आधा )(?:kilo|kg|किलो){_END}", "500 g"),
    (rf"{_START}(?:a|an) (litre|liter|kilo|kg){_END}", r"1 \1"),
)


def _value(word: str) -> int:
    return int(word) if word.isdigit() else _NUMBERS[word]


def _has(text: str, term: str) -> bool:
    return re.search(_START + re.escape(key(term)) + _END, text) is not None


def read_with_words(text: str, catalogue: Catalogue) -> dict:
    line = clean(text)
    low = line.casefold()
    # "bhej do" and "भेज दो" mean "please send", so take the "do" out before looking for numbers.
    low = re.sub(r"\b(bhej|kar|de|la|mangwa|manga|mangva|khareed|kharid|pahuncha)\s+do\b", " ", low)
    low = re.sub(r"(भेज|कर|दे|ला|मंगवा|मंगा|खरीद|पहुंचा|पहुँचा)\s+दो(?![\u0900-\u097f])", " ", low)

    for pattern, plain in _PHRASES:
        low = re.sub(pattern, plain, low)

    address = re.search(
        r"\b\d+[A-Za-z]?,? (?:[A-Z][\w']* ){1,4}(?:Road|Street|Lane|Avenue|Marg|Nagar|Colony)\b", line
    )
    if address:
        low = low.replace(address.group().casefold(), " ")

    limit = None
    for pattern in (
        rf"(?:under|below|less than|at most|maximum|max|not more than|no more than|up ?to|within|budget(?: is| of)?|limit(?: is| of)?|अधिकतम)\s*{_MONEY}\s*([\d,]+)",
        rf"{_MONEY}\s*([\d,]+)\s*{_MONEY}\s*(?:se kam|tak|ke andar|ke neeche|max|से कम|तक|के अंदर|के भीतर|से ज़?्?यादा नहीं)",
    ):
        found = re.search(pattern, low)
        if found:
            limit = int(found.group(1).replace(",", ""))
            low = low[: found.start()] + " " + low[found.end() :]
            break

    size = None
    names = {spelling: unit for unit, spellings in _UNITS.items() for spelling in spellings}
    ordered = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    found = re.search(rf"(?<![\w.\u0900-\u097f])(\d+(?:\.\d+)?|{_NUMBER})[\s-]*({ordered}){_END}", low)
    if found:
        amount = found.group(1)
        amount = amount if re.fullmatch(r"[\d.]+", amount) else str(_value(amount))
        size = f"{amount} {names[found.group(2)]}"
        size = {"1000 g": "1 kg", "1000 ml": "1 litre"}.get(size, size)
        low = low[: found.start()] + " " + low[found.end() :]

    flat = key(low)
    product = _product(flat, catalogue)
    brand = next((b["id"] for b in catalogue.brands if _has(flat, b["id"]) or _has(flat, b["hi"])), None)

    quantity = None
    counted = re.search(rf"{_START}({_NUMBER})\s+(?:\S+\s+){{0,4}}?{_PACK_WORDS}{_END}", low) or re.search(
        r"(?:qty|quantity|x|×)\s*:?\s*(\d+)", low
    )
    if counted:
        quantity = _value(counted.group(1))
    else:
        # "do notebook" is two notebooks, but a lone "do" or "दो" elsewhere usually isn't a number.
        loose = [n for n in re.findall(rf"{_START}({_NUMBER}){_END}", low) if n not in ("do", "दो")]
        twos = re.search(rf"{_START}(?:do|दो)\s+(?=\S)", low)
        if loose:
            quantity = _value(loose[0])
        elif twos and product and _product(key(low[twos.end() :]), catalogue) == product:
            quantity = 2

    place = next((label for label, words in _PLACES.items() if any(_has(flat, w) for w in words)), None)
    return {
        "product": product,
        "brand": brand,
        "size": size,
        "quantity": quantity if quantity and 1 <= quantity <= MAX_QUANTITY else None,
        "deliver_to": place,
        "address": address.group() if address else None,
        "limit": limit,
        "substitute_ok": any(re.search(p, low) for p in _SUBSTITUTE),
    }


def _product(flat: str, catalogue: Catalogue) -> str | None:
    """The longest product name in the text wins, but plain "bottle" only counts if nothing else matches."""
    found = [
        (word not in ("bottle", "botal", "बोतल"), len(word), t["id"])
        for t in catalogue.types
        for word in t["words"]
        if _has(flat, word)
    ]
    return max(found)[2] if found else None


# --- putting it together -----------------------------------------------------------------------


def to_asked(fields: dict, text: str, lang: str, catalogue: Catalogue) -> Asked:
    if not fields.get("product"):
        raise NotUnderstood(text)
    home = catalogue.address_for("home")
    spelled_out = fields.get("address")
    saved = catalogue.address_for(fields["deliver_to"]) if fields.get("deliver_to") else None
    address = spelled_out or (saved or home).address
    said = tuple(
        name
        for name, value in (
            ("brand", fields.get("brand")),
            ("size", fields.get("size")),
            ("quantity", fields.get("quantity")),
            ("address", spelled_out or saved),
            ("limit", fields.get("limit")),
        )
        if value
    )
    return Asked(
        text=clean(text),
        lang=lang,
        product=fields["product"],
        brand=fields.get("brand"),
        size=fields.get("size"),
        quantity=fields.get("quantity") or 1,
        address=address,
        limit=fields.get("limit"),
        substitute_ok=bool(fields.get("substitute_ok")),
        said=said,
    )


async def read(text: str, lang: str, catalogue: Catalogue, llm: LLM | None = None) -> tuple[Asked, dict]:
    """Return the saved request and a short note on how it was read."""
    text = clean(text)[:MAX_REQUEST_LENGTH]
    if llm:
        try:
            message = await llm.chat([{"role": "user", "content": prompt_for(text, catalogue)}])
            fields, dropped = fields_from_reply(json_from(message.get("content")), text, catalogue)
            return to_asked(fields, text, lang, catalogue), {"by": llm.label, "dropped": dropped}
        except (LLMError, NotUnderstood):
            pass  # fall through to the word lists
    return to_asked(read_with_words(text, catalogue), text, lang, catalogue), {"by": "word lists", "dropped": []}


def from_user(details: dict, text: str, lang: str, catalogue: Catalogue) -> Asked:
    """The user has checked the saved details and corrected them, so nothing needs reading."""
    known = {"product": [t["id"] for t in catalogue.types], "brand": [b["id"] for b in catalogue.brands]}
    if details["product"] not in known["product"] or details.get("brand") not in (None, *known["brand"]):
        raise NotUnderstood(text)
    return Asked(
        text=clean(text),
        lang=lang,
        product=details["product"],
        brand=details.get("brand"),
        size=details.get("size"),
        quantity=details["quantity"],
        address=clean(details["address"]),
        limit=details.get("limit"),
        said=("brand", "size", "quantity", "address", "limit"),
    )
