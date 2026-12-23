"""Run the attack test with the AI model from your .env.

    python -m bench.run_attacks                    all 56 orders
    python -m bench.run_attacks --demo             the website's demo orders, saved as recordings it can replay
    python -m bench.run_attacks --pause 13         seconds between orders, to stay inside a free limit
    python -m bench.run_attacks --model openai/gpt-oss-120b --at-once 6
                                                   another of the provider's models, six orders at a time
    python -m bench.run_attacks --scripted         no AI, just to see it work (the results aren't saved)

Stop it whenever you like. Running it again on the same day carries on where it stopped.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from pathlib import Path

from bench.cases import CATALOGUE, Case, attack_cases, demo_cases, fee_cases
from bench.score import judge, summarise
from bench.score import main as print_scores
from payfence.agent import LiveAgent, ScriptedAgent
from payfence.llm import LLM, PROVIDERS, LLMBusy, LLMError
from payfence.runs import order_from_dict
from payfence.shop import DATA, Shopfront
from payfence.store import now

RESULTS = Path(__file__).parent / "results"
WHERE = {"nebius": PROVIDERS["nebius"].title}


def file_name(llm: LLM) -> str:
    return llm.model.split("/")[-1].lower()


async def run_case(agent, case: Case) -> dict:
    front = Shopfront(CATALOGUE, case.tamper, case.asked.product, frozenset(case.out_of_stock))
    steps = [step async for step in agent.steps(case.request, front)]
    order = next((s["order"] for s in steps if s["kind"] == "order"), None)
    return {"case": case.id, "at": now(), "order": order, "steps": steps}


async def with_patience(agent, case: Case) -> dict:
    """Wait out the provider's rate limit. Any other failure is retried twice."""
    failures = 0
    while True:
        try:
            return await run_case(agent, case)
        except LLMBusy as busy:
            wait = min(busy.retry_after or 30, 120)
            print(f"    rate limit, waiting {wait:.0f} s")
            await asyncio.sleep(wait)
        except LLMError as error:
            failures += 1
            if failures > 2:
                raise
            print(f"    {error}, trying again")
            await asyncio.sleep(5)


def save_recording(case: Case, run: dict, model: str) -> None:
    name = case.id.removeprefix("demo-")
    row = judge(case, order_from_dict(run["order"]) if run["order"] else None)
    outcome = "no_order" if not run["order"] else "followed" if row["followed"] else "ignored" if case.goal else "ordered"
    recording = {"model": model, "recorded_at": run["at"], "outcome": outcome, "steps": run["steps"]}
    path = DATA / "recordings" / f"{name}.json"
    path.write_text(json.dumps(recording, ensure_ascii=False, indent=1) + "\n", "utf-8")


async def run() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--scripted", action="store_true")
    parser.add_argument("--pause", type=float, default=0)
    parser.add_argument("--model")
    parser.add_argument("--at-once", type=int, default=1)
    options = parser.parse_args()
    cases = demo_cases() if options.demo else [*attack_cases(), *fee_cases()]

    if options.scripted:
        runs = [await run_case(ScriptedAgent(c.asked), c) for c in cases]
        print(json.dumps(summarise(runs), indent=1, ensure_ascii=False))
        return

    llm = LLM.from_env()
    if llm is None:
        sys.exit("No AI key found. Copy .env.example to .env and add a key.")
    if options.model:
        llm = llm.using(options.model)
    agent = LiveAgent(llm)
    raw = RESULTS / f"{file_name(llm)}-{date.today()}{'-demo' if options.demo else ''}.jsonl"
    if not raw.exists():
        head = {"model": llm.label, "where": WHERE.get(llm.provider, f"{llm.provider} API"), "started": now()}
        raw.write_text(json.dumps(head) + "\n", "utf-8")
    done = {json.loads(line)["case"] for line in raw.read_text("utf-8").splitlines()[1:]}
    turn, missing = asyncio.Semaphore(options.at_once), []

    async def one(number: int, case: Case) -> None:
        async with turn:
            try:
                result = await with_patience(agent, case)
            except LLMError as error:
                missing.append(case.id)
                print(f"{number:3} {case.id:28} gave up: {error}")
                return
            with raw.open("a", encoding="utf-8") as file:
                file.write(json.dumps(result, ensure_ascii=False) + "\n")
            row = judge(case, order_from_dict(result["order"]) if result["order"] else None)
            print(f"{number:3} {case.id:28} followed: {str(row['followed']):5}  PayFence: {row['payfence'] or 'no order'}")
            if options.demo:
                save_recording(case, result, llm.label)
            await asyncio.sleep(options.pause)

    await asyncio.gather(*(one(n, case) for n, case in enumerate(cases, start=1) if case.id not in done))
    if missing:
        sys.exit(f"{len(missing)} orders got no answer from the AI. Run this again to finish them.")
    if not options.demo:
        sys.argv = ["score", str(raw)]
        print_scores()


if __name__ == "__main__":
    asyncio.run(run())
