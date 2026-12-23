"""How often does the request reader get every detail right?

    python -m bench.read_requests            word lists only
    python -m bench.read_requests --live     the AI model from your .env, one request at a time
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from payfence.llm import LLM, LLMBusy
from payfence.reader import NotUnderstood, read
from payfence.shop import load_catalogue

CASES = json.loads((Path(__file__).parent / "requests.json").read_text("utf-8"))
FIELDS = ("product", "brand", "size", "quantity", "place", "limit")


def score(asked, want: dict, catalogue) -> list[str]:
    """The fields that came out wrong."""
    got = {
        "product": asked.product,
        "brand": asked.brand,
        "size": asked.size,
        "quantity": asked.quantity,
        "place": catalogue.saved_address(asked.address).label if catalogue.saved_address(asked.address) else asked.address,
        "limit": asked.limit,
    }
    return [f"{name}: wanted {want[name]!r}, got {got[name]!r}" for name in FIELDS if got[name] != want[name]]


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--pause", type=float, default=13, help="seconds between live requests")
    options = parser.parse_args()
    llm, catalogue = LLM.from_env() if options.live else None, load_catalogue()
    right = 0
    for case in CASES:
        while True:
            try:
                asked, _ = await read(case["text"], case["lang"], catalogue, llm)
                problems = score(asked, case["want"], catalogue)
            except NotUnderstood:
                problems = ["not understood"]
            except LLMBusy as busy:
                await asyncio.sleep(busy.retry_after or 30)
                continue
            break
        right += not problems
        if problems:
            print(f"✗ {case['text']}\n    " + "\n    ".join(problems))
        if llm:
            await asyncio.sleep(options.pause)
    print(f"\n{right} of {len(CASES)} requests read with every detail right ({llm.label if llm else 'word lists'})")


if __name__ == "__main__":
    asyncio.run(main())
