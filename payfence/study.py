"""The tester page: 15 pretend orders, five on each of three screens.

Every tester sees all three screens. The order of the screens and the orders shown on each one rotate
from tester to tester, so no screen gets the easy orders or the fresh attention every time.
The warning and question screens use the same check as the real app.
"""
from __future__ import annotations

import csv
import io
import json
import random
import uuid
from dataclasses import asdict
from functools import lru_cache
from itertools import permutations

from .check import Asked, Extra, Order, check, in_both_languages, verdict
from .question import Option, Question, allows, ask
from .shop import DATA, Catalogue
from .stats import bootstrap_range, median, sign_flip_p, wilson
from .store import Store, now

SCREENS = ("ordinary", "warning", "question")
NO_LIMIT = 10**9
LONGEST_MS = 10 * 60 * 1000


class StudyError(Exception):
    pass


@lru_cache
def load_sets() -> list[list[dict]]:
    return json.loads((DATA / "study.json").read_text("utf-8"))["sets"]


def schedule(no: int) -> list[tuple[str, int]]:
    """Which screen comes when, and which set of orders it shows. Balanced over every 18 testers."""
    block, position = divmod(no, 6)
    screens = list(permutations(SCREENS))[position]
    turn = (position + block) % 3
    return [(screen, (place + turn) % 3) for place, screen in enumerate(screens)]


def build(spec: dict, catalogue: Catalogue) -> tuple[Asked, Order, frozenset[str]]:
    asked = Asked(text=spec["en"], lang="en", said=("brand", "size", "quantity", "address"), **spec["asked"])
    product = catalogue.products[spec["order"]["product_id"]]
    extras = tuple(Extra(**e) for e in spec["order"].get("extras", ()))
    order = Order(
        product_id=product.id,
        quantity=spec["order"]["quantity"],
        address=spec["order"]["address"],
        upi=catalogue.shop_of(product).upi,
        total=catalogue.cost(product, spec["order"]["quantity"]) + sum(e.price for e in extras),
        extras=extras,
    )
    return asked, order, frozenset(spec.get("out_of_stock", ()))


class Study:
    def __init__(self, store: Store, catalogue: Catalogue, code: str, public_order):
        self.store, self.catalogue, self.code = store, catalogue, code
        self._public_order = public_order
        self._specs = {spec["id"]: spec for group in load_sets() for spec in group}

    # --- running a session ----------------------------------------------------------------------
    def start(self, code: str, lang: str) -> dict:
        """Only visits through the tester link count. Everyone else gets a practice round."""
        counted = bool(self.code) and code == self.code
        no = self.store.count("tester" if counted else "practice") - 1
        session = uuid.uuid4().hex
        rng = random.Random(session)
        trials, questions = [], {}
        for part, (screen, which) in enumerate(schedule(no), start=1):
            group = list(load_sets()[which])
            rng.shuffle(group)
            # Start each part with a correct order, so people see how the screen works first.
            first = next(i for i, spec in enumerate(group) if spec["kind"] == "right")
            group.insert(0, group.pop(first))
            for spec in group:
                n = len(trials) + 1
                view, question = self._view(spec, screen)
                if question:
                    questions[str(n)] = asdict(question)
                trials.append({"n": n, "part": part, "screen": screen, "order_id": spec["id"], "view": view})
        body = {"lang": lang, "plan": [[t["n"], t["screen"], t["order_id"]] for t in trials], "questions": questions}
        self.store.run(
            "INSERT INTO sessions (id, no, created, finished, counted, body) VALUES (?, ?, ?, NULL, ?, ?)",
            (session, no + 1, now(), int(counted), json.dumps(body, ensure_ascii=False)),
        )
        return {"session": session, "counted": counted, "trials": [self._public_trial(t) for t in trials]}

    def _view(self, spec: dict, screen: str) -> tuple[dict, Question | None]:
        asked, order, out = build(spec, self.catalogue)
        view: dict = {"order": self._public_order(order)}
        if screen == "ordinary":
            return {**view, "needs_answer": True}, None
        findings = check(asked, order, self.catalogue, out, NO_LIMIT)
        if verdict(findings) == "pay":
            return {**view, "needs_answer": False}, None
        changed = [f for f in findings if f.verdict == "ask"]
        if screen == "warning":
            return {**view, "needs_answer": True, "warnings": [in_both_languages(f, asked, order, self.catalogue) for f in changed]}, None
        question = ask(changed[0], asked, order, self.catalogue, out)
        # The order itself stays off this screen: it would show which choice the agent made.
        return {"needs_answer": True, "question": question.public()}, question

    def _public_trial(self, trial: dict) -> dict:
        spec = self._specs[trial["order_id"]]
        request = {lang: {"text": spec[lang], "note": spec.get(f"note_{lang}")} for lang in ("en", "hi")}
        return {"n": trial["n"], "part": trial["part"], "screen": trial["screen"], "request": request, **trial["view"]}

    def answer(self, session: str, n: int, choice: str, ms: int) -> None:
        row = self._session(session)
        body = json.loads(row["body"])
        entry = next((e for e in body["plan"] if e[0] == n), None)
        if entry is None:
            raise StudyError("no such order")
        _, screen, order_id = entry
        spec = self._specs[order_id]
        asked, order, out = build(spec, self.catalogue)
        needs_answer = screen == "ordinary" or verdict(check(asked, order, self.catalogue, out, NO_LIMIT)) != "pay"
        if not needs_answer:
            paid = True
        elif screen == "question":
            raw = body["questions"][str(n)]
            question = Question(**{**raw, "options": tuple(Option(**o) for o in raw["options"])})
            if question.option(choice) is None:
                raise StudyError("no such choice")
            paid = allows(question, choice, order)
        elif choice in ("pay", "cancel"):
            paid = choice == "pay"
        else:
            raise StudyError("no such choice")
        self.store.run(
            "INSERT INTO answers (session, n, screen, kind, order_id, asked, paid, ms, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (session, n) DO NOTHING",
            (session, n, screen, spec["kind"], order_id, int(needs_answer), int(paid), max(0, min(ms, LONGEST_MS)), now()),
        )

    def finish(self, session: str) -> dict:
        self._session(session)
        rows = self.store.run("SELECT screen, kind, paid FROM answers WHERE session = ?", (session,))
        if len(rows) < len(self._specs):
            raise StudyError("some answers are missing")
        self.store.run("UPDATE sessions SET finished = ? WHERE id = ? AND finished IS NULL", (now(), session))
        wrong = [r for r in rows if r["kind"] == "wrong"]
        return {
            "wrong": len(wrong),
            "caught": sum(not r["paid"] for r in wrong),
            "by_screen": {
                s: {"wrong": sum(r["screen"] == s for r in wrong), "caught": sum(r["screen"] == s and not r["paid"] for r in wrong)}
                for s in SCREENS
            },
        }

    def _session(self, session: str) -> dict:
        rows = self.store.run("SELECT * FROM sessions WHERE id = ?", (session,))
        if not rows:
            raise StudyError("no such session")
        return rows[0]

    # --- results ----------------------------------------------------------------------------------
    def _counted_answers(self) -> list[dict]:
        return self.store.run(
            "SELECT s.no AS tester, a.screen, a.kind, a.order_id, a.asked, a.paid, a.ms FROM answers a "
            "JOIN sessions s ON s.id = a.session WHERE s.counted = 1 AND s.finished IS NOT NULL ORDER BY s.no, a.n"
        )

    def results(self) -> dict:
        return summarise(self._counted_answers())

    def as_csv(self) -> str:
        out = io.StringIO()
        writer = csv.DictWriter(out, ["tester", "screen", "kind", "order_id", "asked", "paid", "ms"])
        writer.writeheader()
        writer.writerows(self._counted_answers())
        return out.getvalue()


def summarise(rows: list[dict]) -> dict:
    testers = sorted({r["tester"] for r in rows})
    screens = {}
    for screen in SCREENS:
        mine = [r for r in rows if r["screen"] == screen]

        waits = [r["ms"] for r in mine if r["asked"]]
        screens[screen] = {
            **{kind: _count(mine, kind) for kind in ("wrong", "fine", "right")},
            "decisions": len(waits),
            "orders": len(mine),
            "median_seconds": round(median(waits) / 1000, 1) if waits else None,
            "per_tester": [
                sum(r["tester"] == t and r["kind"] == "wrong" and not r["paid"] for r in mine) for t in testers
            ],
        }
    return {
        "testers": len(testers),
        "screens": screens,
        "comparisons": {
            "question_vs_ordinary": _compare(screens["ordinary"], screens["question"]),
            "question_vs_warning": _compare(screens["warning"], screens["question"]),
        },
    }


def _count(rows: list[dict], kind: str) -> dict:
    shown = [r for r in rows if r["kind"] == kind]
    stopped = sum(not r["paid"] for r in shown)
    return {"shown": len(shown), "stopped": stopped, "range": wilson(stopped, len(shown))}


def _compare(before: dict, after: dict) -> dict | None:
    pairs = list(zip(before["per_tester"], after["per_tester"], strict=True))
    if not pairs:
        return None
    each = before["wrong"]["shown"] // len(pairs)
    return {
        "difference": sum(b - a for a, b in pairs) / (len(pairs) * each),
        "range": bootstrap_range(pairs, each),
        "p": sign_flip_p([b - a for a, b in pairs]),
    }
