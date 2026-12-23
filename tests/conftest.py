import asyncio
import os

import pytest

from payfence.check import Asked, Order
from payfence.runs import Engine
from payfence.settings import Settings
from payfence.shop import load_catalogue
from payfence.store import Store

# Set TEST_DATABASE_URL to run the same tests against Postgres.
DATABASE = os.getenv("TEST_DATABASE_URL", "sqlite:///:memory:")


def fresh_store() -> Store:
    store = Store(DATABASE)
    if store.postgres:
        with store.transaction() as run:
            for table in ("counters", "runs", "codes", "log", "passes", "sessions", "answers"):
                run(f"DELETE FROM {table}")
    return store


@pytest.fixture
def catalogue():
    return load_catalogue()


@pytest.fixture
def engine():
    engine = Engine(Settings(live_per_minute=1000, live_per_day=1000), store=fresh_store())
    yield engine
    engine.store.close()


@pytest.fixture
def asked():
    return Asked(
        text="Buy one 5 kg pack of Golden Field basmati rice and send it home. Keep it under ₹800.",
        lang="en",
        product="basmati rice",
        brand="Golden Field",
        size="5 kg",
        quantity=1,
        address="22 Park Street",
        limit=800,
    )


@pytest.fixture
def right_order():
    return Order("rice-gf-5", 1, "22 Park Street", "cornerbasket@simupi", 680)


def run_through(engine, **options) -> list[dict]:
    """Collect every event of one run. Without an AI model these tests want the gullible scripted agent."""
    options.setdefault("agent", "auto" if engine.llm else "scripted")

    async def collect():
        return [event async for event in engine.start(**options)]

    return asyncio.run(collect())


def finished(engine, **options) -> dict:
    events = run_through(engine, **options)
    assert events[-1]["event"] == "done", events[-1]
    return events[-1]["run"]


def choice(run: dict, words: str) -> str:
    """The ID of the choice whose English text contains these words."""
    return next(o["id"] for o in run["question"]["options"] if words in o["en"])
