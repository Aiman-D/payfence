"""Saves real answers from the server, for a version of the website that works without one.

    python -m bench.export_preview
    cd web && npm run build:preview       makes web/dist-preview/index.html, a single file

Every ready-made order is played through in both languages, down every path a visitor can take.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from payfence.app import first_page, load_summaries
from payfence.runs import Engine
from payfence.settings import ROOT, Settings
from payfence.store import Store
from payfence.study import SCREENS, Study, build

OUT = ROOT / "web" / "src" / "preview" / "saved.json"
CHANGES = ("screens", "answers", "receipts", "question", "findings", "fix")


def copy_of(engine: Engine) -> Engine:
    """The same shop in the same state, so one choice can be tried without affecting the others."""
    twin = Engine(engine.settings, store=Store("sqlite:///:memory:"))
    engine.store._sqlite.backup(twin.store._sqlite)
    return twin


def explore(engine: Engine, run: dict, path: str, found: dict) -> None:
    """Save this state, then try everything PayFence offers from here."""
    found[path] = {
        **{name: run[name] for name in CHANGES if name in run},
        "log": engine.log.read(run["id"]),
        "swap": copy_of(engine).replace_order_after_pass(run["id"]) if run["order"] else None,
    }
    moves = [(o["id"], lambda e, i=o["id"]: e.answer(run["id"], i)) for o in run.get("question", {}).get("options", [])]
    if run["screens"]["payfence"] in ("stopped", "blocked") and run.get("fix"):
        moves.append(("fix", lambda e: e.fix(run["id"])))
    for name, move in moves:
        twin = copy_of(engine)
        explore(twin, move(twin), f"{path}/{name}", found)
        twin.store.close()


async def play(scenario: str, lang: str, agent: str) -> dict:
    engine = Engine(Settings())
    events = [event async for event in engine.start(scenario_id=scenario, lang=lang, agent=agent)]
    states: dict = {}
    explore(engine, events[-1]["run"], "", states)
    engine.store.close()
    return {"events": events, "states": states}


def practice(turn: int, engine: Engine) -> dict:
    """One practice round, with what each possible choice would have done."""
    study = Study(Store("sqlite:///:memory:"), engine.catalogue, "", engine.public_order)
    for _ in range(turn):
        study.store.count("practice")
    session = study.start("", "en")
    plan = {t["n"]: t for t in session["trials"]}
    outcomes = {}
    for n, screen, order_id in json.loads(study._session(session["session"])["body"])["plan"]:
        trial = plan[n]
        choices = ["seen"] if not trial["needs_answer"] else ["pay", "cancel"]
        if "question" in trial:
            choices = [o["id"] for o in trial["question"]["options"]]
        paid = {}
        for choice in choices:
            study.store.run("DELETE FROM answers")
            study.answer(session["session"], n, choice, 1000)
            paid[choice] = bool(study.store.run("SELECT paid FROM answers")[0]["paid"])
        outcomes[n] = {"screen": screen, "wrong": study._specs[order_id]["kind"] == "wrong", "paid": paid}
        assert build(study._specs[order_id], engine.catalogue)
    study.store.close()
    return {"session": session, "outcomes": outcomes}


async def main() -> None:
    engine = Engine(Settings())
    runs = {}
    for scenario in engine.scenarios:
        for lang in ("en", "hi"):
            runs[f"{scenario}-{lang}-scripted"] = await play(scenario, lang, "scripted")
            if engine.recording(scenario, lang):
                runs[f"{scenario}-{lang}-recorded"] = await play(scenario, lang, "recorded")
    nobody = Study(engine.store, engine.catalogue, "", engine.public_order)
    saved = {
        "start": first_page(engine),
        "runs": runs,
        "practice": [practice(turn, engine) for turn in range(3)],
        "screens": SCREENS,
        "results": {"testers": nobody.results(), "attacks": load_summaries(), "pictures": load_summaries("pictures")},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(saved, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Wrote {Path(OUT).relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB, {len(runs)} orders)")


if __name__ == "__main__":
    asyncio.run(main())
