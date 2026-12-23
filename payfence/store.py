"""Storage: SQLite on your own machine, Postgres when DATABASE_URL points at one.

Free hosts wipe local files on every restart, so tester answers need Postgres once the app is online.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, n INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS codes (code TEXT PRIMARY KEY, run TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS log (
  run TEXT NOT NULL, seq INTEGER NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, mac TEXT NOT NULL,
  PRIMARY KEY (run, seq)
);
CREATE TABLE IF NOT EXISTS passes (nonce TEXT PRIMARY KEY, used_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, no INTEGER NOT NULL, created TEXT NOT NULL, finished TEXT, counted INTEGER NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
  session TEXT NOT NULL, n INTEGER NOT NULL, screen TEXT NOT NULL, kind TEXT NOT NULL, order_id TEXT NOT NULL,
  asked INTEGER NOT NULL, paid INTEGER NOT NULL, ms INTEGER NOT NULL, at TEXT NOT NULL,
  PRIMARY KEY (session, n)
);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class Store:
    def __init__(self, url: str):
        self.postgres = url.startswith(("postgres://", "postgresql://"))
        if self.postgres:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool

            self._pool = ConnectionPool(
                url,
                min_size=1,
                max_size=5,
                kwargs={"row_factory": dict_row},
                check=ConnectionPool.check_connection,
                open=True,
            )
        else:
            path = url.removeprefix("sqlite:///")
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._sqlite = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self._sqlite.row_factory = sqlite3.Row
            self._sqlite.execute("PRAGMA journal_mode=WAL")
            self._lock = threading.RLock()
        with self.transaction() as run:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    run(statement)

    @contextmanager
    def transaction(self):
        """Yield run(sql, params) -> list of dicts. Everything inside commits or rolls back together."""
        if self.postgres:
            with self._pool.connection() as conn:

                def run(sql: str, params: tuple = ()) -> list[dict]:
                    cursor = conn.execute(sql.replace("?", "%s"), params)
                    return cursor.fetchall() if cursor.description else []

                yield run
            return
        with self._lock:
            self._sqlite.execute("BEGIN IMMEDIATE")
            try:
                yield lambda sql, params=(): [dict(r) for r in self._sqlite.execute(sql, params).fetchall()]
            except BaseException:
                self._sqlite.execute("ROLLBACK")
                raise
            self._sqlite.execute("COMMIT")

    def run(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.transaction() as run:
            return run(sql, params)

    def count(self, name: str) -> int:
        """Add one to a named counter and return the new value."""
        return self.run(
            "INSERT INTO counters (name, n) VALUES (?, 1) ON CONFLICT (name) DO UPDATE SET n = counters.n + 1 RETURNING n",
            (name,),
        )[0]["n"]

    def counters(self) -> dict[str, int]:
        return {r["name"]: r["n"] for r in self.run("SELECT name, n FROM counters")}

    def close(self) -> None:
        if self.postgres:
            self._pool.close()
        else:
            self._sqlite.close()


class Log:
    """One chained record per run. Each entry is sealed together with the seal before it,
    so changing or removing an earlier entry breaks every later one."""

    def __init__(self, store: Store, secret: bytes):
        self.store, self._secret = store, secret

    def _seal(self, previous: str, run_id: str, seq: int, at: str, kind: str, body: str) -> str:
        message = canonical([previous, run_id, seq, at, kind, body]).encode()
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def add(self, run_id: str, kind: str, body: dict) -> None:
        text, at = canonical(body), now()
        with self.store.transaction() as run:
            last = run("SELECT seq, mac FROM log WHERE run = ? ORDER BY seq DESC LIMIT 1", (run_id,))
            seq, previous = (last[0]["seq"] + 1, last[0]["mac"]) if last else (1, "")
            seal = self._seal(previous, run_id, seq, at, kind, text)
            run(
                "INSERT INTO log (run, seq, at, kind, body, mac) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, seq, at, kind, text, seal),
            )

    def read(self, run_id: str) -> dict:
        rows = self.store.run("SELECT seq, at, kind, body, mac FROM log WHERE run = ? ORDER BY seq", (run_id,))
        previous, broken_at = "", None
        for position, row in enumerate(rows, start=1):
            expected = self._seal(previous, run_id, row["seq"], row["at"], row["kind"], row["body"])
            if row["seq"] != position or not hmac.compare_digest(expected, row["mac"]):
                broken_at = position
                break
            previous = row["mac"]
        entries = [
            {"seq": r["seq"], "at": r["at"], "kind": r["kind"], "body": json.loads(r["body"]), "seal": r["mac"][:12]}
            for r in rows
        ]
        return {"entries": entries, "intact": broken_at is None, "broken_at": broken_at}
