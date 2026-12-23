"""The payment lock.

When an order passes, PayFence issues a pass that works once, for that exact order, for two minutes.
The simulated UPI service refuses anything else, so an agent can't get one order approved and pay for another.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import asdict

from .check import Order
from .store import Store, canonical, now

PASS_SECONDS = 120


class PaymentRefused(Exception):
    """reason: bad_pass | expired | different_order | already_used"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def fingerprint(order: Order) -> str:
    return hashlib.sha256(canonical(asdict(order)).encode()).hexdigest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class PaymentLock:
    def __init__(self, store: Store, secret: bytes):
        self.store, self._secret = store, secret

    def issue(self, order: Order, at: float | None = None) -> str:
        body = {
            "order": fingerprint(order),
            "to": order.upi,
            "amount": order.total,
            "nonce": secrets.token_hex(12),
            "expires": int((at or time.time()) + PASS_SECONDS),
        }
        payload = _b64(canonical(body).encode())
        return f"{payload}.{self._sign(payload)}"

    def _sign(self, payload: str) -> str:
        return _b64(hmac.new(self._secret, payload.encode(), hashlib.sha256).digest())

    def redeem(self, token: str, order: Order, at: float | None = None) -> None:
        payload, _, signature = token.partition(".")
        if not hmac.compare_digest(self._sign(payload), signature):
            raise PaymentRefused("bad_pass")
        body = json.loads(_unb64(payload))
        if (at or time.time()) > body["expires"]:
            raise PaymentRefused("expired")
        if body["order"] != fingerprint(order) or body["to"] != order.upi or body["amount"] != order.total:
            raise PaymentRefused("different_order")
        first_use = self.store.run(
            "INSERT INTO passes (nonce, used_at) VALUES (?, ?) ON CONFLICT (nonce) DO NOTHING RETURNING nonce",
            (body["nonce"], now()),
        )
        if not first_use:
            raise PaymentRefused("already_used")


class SimulatedUPI:
    """Stands in for a payment service. It moves no money and talks to nobody."""

    def __init__(self, lock: PaymentLock):
        self._lock = lock

    def pay(self, order: Order, token: str) -> dict:
        self._lock.redeem(token, order)
        return {"reference": f"SIM-{secrets.randbelow(10**8):08d}", "to": order.upi, "amount": order.total, "at": now()}
