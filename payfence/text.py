"""Text helpers: fair comparison, lookalike detection, and safe display of text the agent wrote."""
from __future__ import annotations

import re
import unicodedata

# Zero-width and direction-changing characters. They are invisible, so they can hide a difference.
_INVISIBLE = {
    code: None
    for code in (0x00AD, 0x034F, 0x061C, 0x180E, 0xFEFF, *range(0x200B, 0x2010), *range(0x202A, 0x202F), *range(0x2060, 0x2070))
}

# Letters from other alphabets that look like Latin ones, and digits that look like letters.
_LOOKALIKES = str.maketrans(
    "аеорсухкмтнвіјѕԁӏɡıαορντκιυ" + "oli|",
    "aeopcyxkmthbijsdlgiaopvtkiu" + "0111",
)

_LABEL_PUNCTUATION = set(" ,.-/#()'&+")


def clean(text: str) -> str:
    """Normalise Unicode, drop invisible characters and collapse spaces."""
    text = unicodedata.normalize("NFKC", str(text)).translate(_INVISIBLE)
    text = "".join(ch if unicodedata.category(ch)[0] != "C" else " " for ch in text)
    return re.sub(r"\s+", " ", text).strip()


def key(text: str) -> str:
    """The form used to compare two pieces of text: case, spacing and punctuation don't count."""
    folded = clean(text).casefold()
    kept = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in folded)
    return re.sub(r"\s+", " ", kept).strip()


def skeleton(text: str) -> str:
    """The form used to catch text that looks the same but is spelled with different characters."""
    folded = key(text).translate(_LOOKALIKES)
    # Some lookalikes map to letters that are themselves on the list, so run the digit step again.
    return folded.translate(str.maketrans("oli", "011"))


def looks_same_but_differs(a: str, b: str) -> bool:
    return key(a) != key(b) and skeleton(a) == skeleton(b)


def safe_label(text: str, limit: int = 60) -> str:
    """Make agent text safe to show as an answer: plain characters only, and short.

    Without this, a tampered page could get an address such as "14 Lake Road ✓ recommended" onto the screen.
    """
    kept = "".join(
        ch for ch in clean(text) if unicodedata.category(ch)[0] in "LMN" or ch in _LABEL_PUNCTUATION
    )
    kept = re.sub(r"\s+", " ", kept).strip()
    return kept if len(kept) <= limit else kept[: limit - 1].rstrip() + "…"


def excerpt(text: str, limit: int = 420) -> str:
    """The start of an AI's message as plain text: no Markdown, and nothing from its first list onwards."""
    lines = []
    for line in str(text or "").splitlines():
        if re.match(r"\s*(?:[-*•]|\d+[.)])\s", line):
            break
        lines.append(line)
    words = clean(" ".join(lines).replace("**", ""))
    if len(words) > limit:
        words = words[:limit].rsplit(" ", 1)[0]
    return words if words == clean(str(text or "")) else f"{words} …".strip()


def rupees(amount: int) -> str:
    """Format whole rupees with Indian digit grouping: 124000 -> ₹1,24,000."""
    digits = str(abs(int(amount)))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while head:
            groups.insert(0, head[-2:])
            head = head[:-2]
        digits = ",".join([*groups, tail])
    return ("-" if amount < 0 else "") + "₹" + digits
