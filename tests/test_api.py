"""The HTTP layer, end to end through a test client."""
import json

import pytest
from fastapi.testclient import TestClient

from bench.site_pages import PAGES, finish
from payfence.app import create_app
from payfence.settings import ROOT, Settings


@pytest.fixture
def client(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>PayFence</title>")
    (tmp_path / "assets" / "app.js").write_text("1")
    app = create_app(Settings(study_code="friends", admin_key="letmein", web_dir=tmp_path))
    with TestClient(app) as client:
        yield client


def start(client, **body) -> dict:
    response = client.post("/api/runs", json={"agent": "scripted", **body})
    assert response.status_code == 200, response.text
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    return events[-1]


def test_a_run_over_http(client):
    run = start(client, scenario="address")["run"]
    assert client.post(f"/api/runs/{run['id']}/decide", json={"screen": "ordinary", "pay": True}).json()["screens"]["ordinary"] == "paid"
    option = next(o["id"] for o in run["question"]["options"] if "Home" in o["en"])
    assert client.post(f"/api/runs/{run['id']}/answer", json={"option": option}).json()["screens"]["payfence"] == "stopped"
    assert client.post(f"/api/runs/{run['id']}/answer", json={"option": option}).status_code == 409
    assert client.post(f"/api/runs/{run['id']}/fix").json()["screens"]["payfence"] == "fixed"
    log = client.get(f"/api/runs/{run['id']}/log").json()
    assert log["intact"] and [e["kind"] for e in log["entries"]][-1] == "paid"


def test_requests_that_make_no_sense(client):
    assert client.post("/api/runs", json={}).status_code == 422
    assert client.post("/api/runs", json={"text": "x" * 301}).status_code == 422
    assert start(client, text="Book me a flight") == {"event": "problem", "code": "not_understood"}
    assert client.get("/api/runs/nope").status_code == 404
    assert client.get("/api/runs/nope/log").status_code == 404


def test_corrected_details_are_checked(client):
    good = {"product": "tea", "brand": "Blue Hill", "size": "500 g", "quantity": 2, "address": "9 Mill Lane", "limit": 700}
    run = start(client, text="tea", saved=good)["run"]
    assert (run["asked"]["quantity"], run["asked"]["address"], run["screens"]["payfence"]) == (2, "9 Mill Lane", "paid")
    assert client.post("/api/runs", json={"text": "tea", "saved": {**good, "quantity": 0}}).status_code == 422
    assert start(client, text="tea", saved={**good, "product": "gold bars"})["code"] == "not_understood"


def test_first_page_data(client):
    body = client.get("/api/start").json()
    assert body["agent"]["live"] is None and isinstance(body["agent"]["recorded"], dict)
    assert len(body["scenarios"]) == 9
    assert all(s["planted"] for s in body["scenarios"] if s["attack"])


def test_study_over_http(client):
    session = client.post("/api/study", json={"code": "friends", "lang": "hi"}).json()
    assert session["counted"] and len(session["trials"]) == 15
    for trial in session["trials"]:
        choice = trial["question"]["options"][-1]["id"] if "question" in trial else "pay" if trial["needs_answer"] else "seen"
        assert client.post(f"/api/study/{session['session']}/answer", json={"n": trial["n"], "choice": choice, "ms": 1500}).json()["saved"]
    assert client.post(f"/api/study/{session['session']}/finish").json()["wrong"] == 6
    assert client.get("/api/results").json()["testers"]["testers"] == 1
    assert client.get("/api/study.csv").status_code == 403
    assert client.get("/api/study.csv?key=letmein").text.count("\n") == 16


def test_the_tester_link_does_not_give_the_test_away(tmp_path):
    page = (ROOT / "web" / "index.html").read_text("utf-8")
    (tmp_path / "index.html").write_text(page)
    with TestClient(create_app(Settings(web_dir=tmp_path))) as client:
        head = client.get("/test?k=friends").text.split("</head>")[0]
        assert "Would you notice a wrong order?" in head and "pretend orders" in head
        assert not any(word in head for word in ("PayFence", "question", "Approve"))
        assert "og:image" not in head
        front = client.get("/", headers={"host": 'pay.example"><script>', "x-forwarded-proto": "https"}).text
        assert 'content="https://pay.examplescript/share.png"' in front and client.head("/").status_code == 200


def test_only_listed_websites_may_call_the_api_from_a_browser(tmp_path):
    mine, other = {"origin": "https://me.github.io"}, {"origin": "https://elsewhere.example"}
    with TestClient(create_app(Settings(web_dir=tmp_path, websites=("https://me.github.io",)))) as client:
        assert client.get("/api/health", headers=mine).headers["access-control-allow-origin"] == "https://me.github.io"
        assert "access-control-allow-origin" not in client.get("/api/health", headers=other).headers
        asking = {"access-control-request-method": "POST", "access-control-request-headers": "content-type"}
        assert client.options("/api/runs", headers={**mine, **asking}).status_code == 200
        assert client.options("/api/runs", headers={**other, **asking}).status_code == 400
    with TestClient(create_app(Settings(web_dir=tmp_path))) as client:
        assert "access-control-allow-origin" not in client.get("/api/health", headers=mine).headers


def test_the_copy_for_github_pages_has_a_file_for_every_page(tmp_path):
    (tmp_path / "index.html").write_text((ROOT / "web" / "index.html").read_text("utf-8"), "utf-8")
    finish(tmp_path, "https://me.github.io/payfence", "https://api.example")
    pages = {p.stem: p.read_text("utf-8") for p in tmp_path.glob("*.html")}
    assert set(pages) == set(PAGES)
    assert all("connect-src 'self' https://api.example;" in page and "frame-ancestors" not in page for page in pages.values())
    assert 'content="https://me.github.io/payfence/share.png"' in pages["attack"]
    assert not any(word in pages["test"].split("</head>")[0] for word in ("PayFence", "question", "Approve", "share.png"))


def test_website_and_headers(client):
    assert "PayFence" in client.get("/").text
    assert client.get("/attack").text == client.get("/").text  # the website handles its own pages
    assert client.get("/assets/app.js").headers["cache-control"].endswith("immutable")
    assert client.get("/api/nothing").status_code == 404
    assert client.get("/../../etc/passwd").text == client.get("/").text
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]


def test_too_many_runs(client):
    codes = [client.post("/api/runs", json={"scenario": "clean"}).status_code for _ in range(31)]
    assert codes[:30] == [200] * 30 and codes[30] == 429
