"""Remote orders (arm, disarm, status) that a hacker on the Wi-Fi cannot forge.

1. The laptop asks for a nonce: a random number used once.
2. It answers with HMAC-SHA256(password, nonce + order).
The password never travels, and a recorded order is useless the second time.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable

ORDERS = ("arm", "disarm", "status")


def sign(password: str, nonce: str, order: str) -> str:
    return hmac.new(password.encode(), f"{nonce}:{order}".encode(), hashlib.sha256).hexdigest()


class RemoteControl:
    _LIFETIME = 30  # seconds
    _MAX_NONCES = 100

    def __init__(self, password: str, clock: Callable[[], float] = time.monotonic):
        self._password = password
        self._clock = clock
        self._nonces: OrderedDict[str, float] = OrderedDict()
        self._lock = threading.Lock()

    def new_nonce(self) -> str:
        nonce = secrets.token_hex(16)
        with self._lock:
            self._nonces[nonce] = self._clock() + self._LIFETIME
            while len(self._nonces) > self._MAX_NONCES:
                self._nonces.popitem(last=False)
        return nonce

    def refusal(self, order: str, nonce: str, signature: str) -> str | None:
        """Return None when the order is valid, otherwise the reason of the refusal."""
        with self._lock:
            expires = self._nonces.pop(nonce, None)  # used once, even if the order is wrong
        if not self._password:
            return "remote control is not configured"
        if order not in ORDERS:
            return "unknown order"
        if expires is None:
            return "order without a valid number, or replayed order"
        if self._clock() > expires:
            return "order too old"
        if not hmac.compare_digest(sign(self._password, nonce, order).encode(), signature.encode()):
            return "wrong password"
        return None
