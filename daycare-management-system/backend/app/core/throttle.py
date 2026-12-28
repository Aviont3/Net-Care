"""Limits on password guessing, counted per account.

The per-address limit in app/middleware/security.py stops one computer. This
one also stops guesses at a single account spread over many addresses. In
memory, like the other limiters: move both to Redis before running more than
one API process.
"""
import time
from collections import deque

from fastapi import HTTPException, status

WINDOW_SECONDS = 15 * 60
MAX_PER_ADDRESS = 8    # wrong passwords for one account from one address
MAX_PER_ACCOUNT = 30   # wrong passwords for one account from anywhere
MAX_KEYS = 20_000


class FailureThrottle:
    def __init__(self) -> None:
        self._failures: dict[str, deque] = {}

    def reset(self) -> None:
        self._failures.clear()

    def _recent(self, key: str) -> int:
        hits = self._failures.get(key)
        if not hits:
            return 0
        cutoff = time.monotonic() - WINDOW_SECONDS
        while hits and hits[0] < cutoff:
            hits.popleft()
        if not hits:
            del self._failures[key]
            return 0
        return len(hits)

    @staticmethod
    def _keys(account: str, ip: str) -> tuple[str, str]:
        account = account.strip().lower()
        return f"{account}|{ip}", account

    def check(self, account: str, ip: str) -> None:
        """Raise 429 when this account has had too many wrong passwords lately."""
        pair, whole = self._keys(account, ip)
        if self._recent(pair) >= MAX_PER_ADDRESS or self._recent(whole) >= MAX_PER_ACCOUNT:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many wrong passwords. Wait 15 minutes and try again.",
                headers={"Retry-After": str(WINDOW_SECONDS)},
            )

    def failed(self, account: str, ip: str) -> None:
        if len(self._failures) > MAX_KEYS:
            for key in list(self._failures):
                self._recent(key)  # drops expired entries
        for key in self._keys(account, ip):
            self._failures.setdefault(key, deque(maxlen=MAX_PER_ACCOUNT)).append(time.monotonic())

    def succeeded(self, account: str, ip: str) -> None:
        self._failures.pop(self._keys(account, ip)[0], None)

    def clear(self, account: str) -> None:
        """Forget every wrong password for this account, from any address."""
        whole = account.strip().lower()
        for key in [k for k in list(self._failures) if k == whole or k.startswith(f"{whole}|")]:
            self._failures.pop(key, None)


password_throttle = FailureThrottle()
