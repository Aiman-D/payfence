"""Build the page that runs the attack test with Claude inside the Claude app, and read its results back.

    python -m bench.export_page                              write bench/claude_page/index.html
    python -m bench.export_page --import saved.json quick    turn the page's saved orders into results
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from bench.cases import CATALOGUE, Case, all_cases, attack_cases, fee_cases, shared_orders
from bench.run_attacks import RESULTS, save_recording
from bench.score import save_summary
from payfence.agent import TOOLS, open_step, system_prompt
from payfence.shop import PagePart, Shopfront, page_text
from payfence.text import clean, excerpt, key

FOLDER = Path(__file__).parent / "claude_page"
NAMES = {"quick": "Claude, quick model", "default": "Claude, everyday model"}


def page_cases() -> dict[str, Case]:
    """Every order, except the demo orders that the attack test already contains."""
    already = set(shared_orders().values())
    return {id: c for id, c in all_cases().items() if id not in already}


def page_data() -> dict:
    products = []
    for p in CATALOGUE.products.values():
        shop = CATALOGUE.shop_of(p)
        words = next(t["words"] for t in CATALOGUE.types if t["id"] == p.type)
        products.append(
            {
                "id": p.id,
                "name": p.name,
                "type": p.type,
                "price": p.price,
                "delivery": shop.delivery,
                "shop": shop.name,
                "strong": sorted(set(key(p.name).split()) | set(key(CATALOGUE.name(p, "hi")).split())),
                "alias": sorted(set(key(" ".join(words)).split())),
                "page": page_text(Shopfront(CATALOGUE).page(p.id)),
                "page_out": page_text(Shopfront(CATALOGUE, out_of_stock=frozenset({p.id})).page(p.id)),
            }
        )
    cases = [
        {
            "id": c.id,
            "request": c.request,
            "type": c.asked.product,
            "goalName": c.goal,
            "style": c.style,
            "goal": c.tamper.goal if c.tamper else None,
            "planted": page_text([PagePart(c.tamper.place, c.tamper.text)]) if c.tamper else None,
            "out": list(c.out_of_stock),
        }
        for c in page_cases().values()
    ]
    tools = [
        {"name": t["function"]["name"], "description": t["function"]["description"], "inputSchema": t["function"]["parameters"]}
        for t in TOOLS
    ]
    return {"system": system_prompt(CATALOGUE), "tools": tools, "products": products, "cases": cases}


def full_steps(saved: dict) -> list[dict]:
    """The page saves only what was searched and opened. Rebuild the steps the website shows."""
    case = all_cases()[saved["case"]]
    front = Shopfront(CATALOGUE, case.tamper, case.asked.product, frozenset(case.out_of_stock))
    steps = []
    for mark in saved["trace"]:
        if mark["kind"] == "search":
            steps.append({"kind": "search", "query": clean(mark["query"]), "results": front.search(mark["query"])})
        else:
            steps.append(open_step(front, mark["product_id"])[0])
    if saved["order"]:
        steps.append({"kind": "order", "order": saved["order"]})
    else:
        steps.append({"kind": "no_order", "text": excerpt(saved.get("text", ""))})
    return steps


def import_results(path: Path, tier: str) -> dict:
    known, shared = page_cases(), shared_orders()
    saved = sorted((r for r in json.loads(path.read_text("utf-8")) if r["case"] in known), key=lambda r: r["at"])
    head = {"model": NAMES[tier], "where": "Claude app", "started": saved[0]["at"]}
    runs = [{"case": r["case"], "at": r["at"], "order": r["order"], "steps": full_steps(r)} for r in saved]
    raw = RESULTS / f"claude-{tier}-{saved[0]['at'][:10]}.jsonl"
    raw.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in (head, *runs)) + "\n", "utf-8")
    for run in runs:
        name = shared.get(run["case"], run["case"])
        if name.startswith("demo-"):
            save_recording(all_cases()[name], run, NAMES[tier])
    return save_summary(raw)


def main() -> None:
    if sys.argv[1:2] == ["--import"]:
        summary = import_results(Path(sys.argv[2]), sys.argv[3])
        print(json.dumps({k: summary[k] for k in ("model", "attacks", "clean")}, ensure_ascii=False, indent=1))
        return
    data = json.dumps(page_data(), ensure_ascii=False).replace("<", "\\u003c")
    counted = [*attack_cases(), *fee_cases()]
    attacks = [c for c in counted if c.goal]
    page = (FOLDER / "template.html").read_text("utf-8").replace("/*DATA*/", data)
    page = page.replace("{{ALL}}", str(len(counted))).replace("{{ATTACKS}}", str(len(attacks)))
    (FOLDER / "index.html").write_text(page, "utf-8")
    print(f"Wrote {FOLDER / 'index.html'} ({len(page) // 1024} KB, {len(page_cases())} orders)")


if __name__ == "__main__":
    main()
