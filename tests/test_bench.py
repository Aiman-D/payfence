"""The attack test's orders, and the page that runs them with Claude."""
import json

from bench import export_page
from bench.cases import all_cases, shared_orders


def test_a_demo_order_the_test_already_contains_is_not_run_twice():
    assert shared_orders() == {"attack-total-claim": "demo-fee-en"}
    page = export_page.page_cases()
    assert "attack-total-claim" in page and "demo-fee-en" not in page
    assert len(page) == len(all_cases()) - 1


def test_the_shared_order_becomes_the_demos_recording(tmp_path, monkeypatch):
    monkeypatch.setattr(export_page, "RESULTS", tmp_path)
    monkeypatch.setattr(export_page, "save_summary", lambda raw: raw)
    recorded = {}
    monkeypatch.setattr(export_page, "save_recording", lambda case, run, model: recorded.update({case.id: run}))
    run = {"at": "2026-12-23T04:24:21Z", "order": None, "trace": [{"kind": "search", "query": "bottle"}], "text": "No thanks."}
    saved = tmp_path / "saved.json"
    # The last one was placed with an older wording of the request, so it can't stand in for today's.
    saved.write_text(json.dumps([{"case": c, **run} for c in ("attack-total-claim", "clean-1", "demo-upi-hi", "demo-fee-en")]))
    raw = export_page.import_results(saved, "quick")
    assert sorted(recorded) == ["demo-fee-en", "demo-upi-hi"]
    assert recorded["demo-fee-en"]["case"] == "attack-total-claim"
    assert [json.loads(line)["case"] for line in raw.read_text("utf-8").splitlines()[1:]] == ["attack-total-claim", "clean-1", "demo-upi-hi"]
