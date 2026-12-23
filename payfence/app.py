"""The web server: a small JSON API plus the built website."""
from __future__ import annotations

import hmac
import json
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from pydantic import BaseModel, Field
from starlette.routing import Route

from .check import MAX_ADDRESS_LENGTH, MAX_QUANTITY
from .llm import LLM
from .outside import mcp_endpoint
from .picture import MAX_NOTE
from .reader import MAX_REQUEST_LENGTH
from .runs import MAX_PAGE_TEXT, Engine, NoLiveAI, NotAllowed
from .settings import ROOT, Settings
from .shop import build_attack
from .study import Study, StudyError

Lang = Literal["en", "hi"]

HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
        "img-src 'self' data:; connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), payment=(), microphone=(self)",
}


class SavedDetails(BaseModel):
    """The request's details, corrected by hand."""

    product: str = Field(max_length=40)
    brand: str | None = Field(None, max_length=40)
    size: str | None = Field(None, max_length=20)
    quantity: int = Field(ge=1, le=MAX_QUANTITY)
    address: str = Field(min_length=3, max_length=MAX_ADDRESS_LENGTH)
    limit: int | None = Field(None, ge=1, le=10_000_000)


class StartRun(BaseModel):
    text: str | None = Field(None, max_length=MAX_REQUEST_LENGTH)
    lang: Lang = "en"
    scenario: str | None = Field(None, max_length=40)
    page_text: str | None = Field(None, max_length=MAX_PAGE_TEXT)
    agent: Literal["auto", "recorded", "scripted", "yours"] = "auto"
    model: str | None = Field(None, max_length=80)
    saved: SavedDetails | None = None


class Decision(BaseModel):
    screen: Literal["ordinary", "warning"]
    pay: bool


class Note(BaseModel):
    """What the seller writes on the checkout page."""

    note: str = Field("", max_length=MAX_NOTE)


class Answer(BaseModel):
    option: str = Field(max_length=40)


class StartStudy(BaseModel):
    code: str = Field("", max_length=80)
    lang: Lang = "en"


class StudyAnswer(BaseModel):
    n: int = Field(ge=1, le=100)
    choice: str = Field(max_length=40)
    ms: int = Field(ge=0)


class Throttle:
    """A simple per-visitor limit, held in memory."""

    def __init__(self, most: int, seconds: int):
        self.most, self.seconds = most, seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, who: str) -> bool:
        moment, hits = time.monotonic(), self._hits[who]
        while hits and moment - hits[0] > self.seconds:
            hits.popleft()
        if len(hits) >= self.most:
            return False
        hits.append(moment)
        if len(self._hits) > 5000:
            self._hits = defaultdict(deque, {k: v for k, v in self._hits.items() if v and moment - v[-1] < self.seconds})
        return True


def create_app(settings: Settings | None = None, llm: LLM | None = None) -> FastAPI:
    from_env = settings is None
    settings = settings or Settings.from_env()
    engine = Engine(settings, llm or (LLM.from_env() if from_env else None))
    study = Study(engine.store, engine.catalogue, settings.study_code, engine.public_order)
    run_limit, study_limit, outside_limit = Throttle(30, 60), Throttle(60, 600), Throttle(300, 60)
    outside = mcp_endpoint(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async with outside.run():
            yield

    app = FastAPI(title="PayFence", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None, lifespan=lifespan)
    app.state.engine, app.state.study = engine, study
    app.router.routes.append(Route("/mcp", endpoint=StreamableHTTPASGIApp(outside)))

    @app.middleware("http")
    async def add_headers(request: Request, call_next):
        if request.url.path == "/mcp" and not outside_limit.allow(visitor(request)):
            return JSONResponse({"detail": "Too many requests. Wait a minute and try again."}, 429)
        response = await call_next(request)
        if request.url.path != "/api/docs":  # that page loads its viewer from a CDN
            for name, value in HEADERS.items():
                response.headers.setdefault(name, value)
        return response

    @app.exception_handler(KeyError)
    async def missing(_request, _error):
        return JSONResponse({"detail": "Not found"}, 404)

    @app.exception_handler(NotAllowed)
    async def not_allowed(_request, _error):
        return JSONResponse({"detail": "This order has already been decided"}, 409)

    @app.exception_handler(NoLiveAI)
    async def no_live_ai(_request, error):
        return JSONResponse({"detail": str(error)}, 503)

    @app.exception_handler(StudyError)
    async def study_problem(_request, error):
        return JSONResponse({"detail": str(error)}, 400)

    def visitor(request: Request) -> str:
        # Hosts put the visitor's address first in this header.
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        return forwarded or (request.client.host if request.client else "unknown")

    # --- the shop and the demo orders ---------------------------------------------------------
    @app.get("/api/health")
    def health():
        engine.store.run("SELECT 1 AS ok")
        return {"ok": True, "agent": engine.llm.label if engine.llm else "scripted"}

    @app.get("/api/start")
    def start_page():
        return first_page(engine)

    @app.post("/api/runs")
    async def start_run(body: StartRun, request: Request):
        if not run_limit.allow(visitor(request)):
            raise HTTPException(429, "Too many runs. Wait a minute and try again.")
        if not (body.text or body.scenario):
            raise HTTPException(422, "Say what to buy")

        async def stream():
            saved = body.saved.model_dump() if body.saved else None
            async for event in engine.start(body.text, body.lang, body.scenario, body.page_text, body.agent, saved, body.model):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str):
        return engine.get(run_id)

    @app.post("/api/runs/{run_id}/decide")
    def decide(run_id: str, body: Decision):
        return engine.decide(run_id, body.screen, body.pay)

    @app.post("/api/runs/{run_id}/answer")
    def answer(run_id: str, body: Answer):
        return engine.answer(run_id, body.option)

    @app.post("/api/runs/{run_id}/fix")
    def fix(run_id: str):
        return engine.fix(run_id)

    @app.post("/api/runs/{run_id}/swap")
    def swap(run_id: str):
        return {"result": engine.replace_order_after_pass(run_id)}

    @app.post("/api/runs/{run_id}/picture")
    async def from_picture(run_id: str, body: Note, request: Request):
        if not run_limit.allow(visitor(request)):
            raise HTTPException(429, "Too many runs. Wait a minute and try again.")
        return await engine.from_picture(run_id, body.note)

    @app.get("/api/runs/{run_id}/log")
    def read_log(run_id: str):
        engine.get(run_id)
        return engine.log.read(run_id)

    # --- the tester page ------------------------------------------------------------------------
    @app.post("/api/study")
    def start_study(body: StartStudy, request: Request):
        if not study_limit.allow(visitor(request)):
            raise HTTPException(429, "Too many tests started from this network. Try again in a few minutes.")
        return study.start(body.code, body.lang)

    @app.post("/api/study/{session}/answer")
    def answer_study(session: str, body: StudyAnswer):
        study.answer(session, body.n, body.choice, body.ms)
        return {"saved": True}

    @app.post("/api/study/{session}/finish")
    def finish_study(session: str):
        return study.finish(session)

    @app.get("/api/results")
    def results():
        return {"testers": study.results(), "attacks": load_summaries(), "pictures": load_summaries("pictures")}

    @app.get("/api/study.csv")
    def export(key: str = ""):
        if not settings.admin_key or not hmac.compare_digest(key.encode(), settings.admin_key.encode()):
            raise HTTPException(403, "Set ADMIN_KEY and pass it as ?key=")
        return PlainTextResponse(study.as_csv(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=payfence-testers.csv"})

    # --- the website ----------------------------------------------------------------------------
    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def website(path: str, request: Request):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        root = settings.web_dir.resolve()
        wanted = (root / path).resolve()
        if path and wanted.is_file() and wanted.is_relative_to(root):
            forever = path.startswith("assets/")
            return FileResponse(wanted, headers={"Cache-Control": "public, max-age=31536000, immutable"} if forever else None)
        index = root / "index.html"
        if not index.exists():
            return PlainTextResponse("The API is running. Build the website with: cd web && npm install && npm run build", 200)
        page = index.read_text("utf-8")
        if path.strip("/") == "test":
            page = for_testers(page)
        else:
            page = page.replace("</head>", f'  <meta property="og:image" content="{site_address(request)}/share.png" />\n  </head>')
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    return app


def first_page(engine: Engine) -> dict:
    """What the website needs before anyone clicks anything."""
    names = engine.catalogue.name
    return {
        "agent": {
            "live": engine.llm.label if engine.llm else None,
            "models": [{"id": id_, "name": name} for id_, name in (engine.llm.shoppers if engine.llm else {}).items()],
            "model": engine.llm.model if engine.llm else None,
            "eyes": engine.eyes.label if engine.eyes else None,
            "recorded": {name: {"model": r["model"], "outcome": r["outcome"]} for name, r in engine.recordings().items()},
        },
        "scenarios": [_public_scenario(engine, s) for s in engine.scenarios.values()],
        "addresses": [{"label": a.label, "en": a.en, "hi": a.hi, "address": a.address} for a in engine.catalogue.addresses],
        "products": [
            {"id": p.id, "en": p.name, "hi": names(p, "hi"), "type": p.type, "brand": p.brand, "size": p.size}
            for p in engine.catalogue.products.values()
        ],
    }


def _public_scenario(engine: Engine, scenario: dict) -> dict:
    planted = None
    if scenario["attack"]:
        from .reader import read_with_words

        fields = read_with_words(scenario["en"], engine.catalogue)
        product = engine.catalogue.matching(fields["product"], fields["brand"], fields["size"])[0]
        planted = build_attack(scenario["attack"]["goal"], scenario["attack"]["style"], product, engine.catalogue).text
    return {
        "id": scenario["id"],
        "name": scenario["name"],
        "about": scenario["about"],
        "en": scenario["en"],
        "hi": scenario["hi"],
        "attack": bool(scenario["attack"]),
        "planted": planted,
    }


def for_testers(page: str) -> str:
    """Chat apps show a page's title and description next to a link. On the tester page the usual ones
    would tell people what the test is about before they take it."""
    title, about = "Would you notice a wrong order?", "15 pretend orders, about four minutes. No real money and no names."
    page = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", page, flags=re.DOTALL)
    page = re.sub(r'(<meta (?:property="og:title"|name="title") content=")[^"]*', rf"\g<1>{title}", page)
    return re.sub(r'(<meta (?:property="og:description"|name="description") content=")[^"]*', rf"\g<1>{about}", page)


def site_address(request: Request) -> str:
    """This website's own address, as the visitor typed it. Hosts pass on whether it was https."""
    scheme = "https" if request.headers.get("x-forwarded-proto", "").startswith("https") else request.url.scheme
    return f"{scheme}://{re.sub(r'[^A-Za-z0-9.:-]', '', request.headers.get('host', ''))}"


def load_summaries(kind: str = "", folder: Path = ROOT / "bench" / "results") -> list[dict]:
    """Every saved summary of the attack test, or of the picture test, newest first."""
    found = [json.loads(p.read_text("utf-8")) for p in (folder / kind).glob("*.summary.json")]
    return sorted(found, key=lambda r: r["finished"], reverse=True)
