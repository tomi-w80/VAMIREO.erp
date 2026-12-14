"""Einfache Begrenzung fehlgeschlagener Anmeldungen (AUTH-008).

Im Speicher des API-Prozesses – ausreichend für den Betrieb mit einem API-Container.
Bei mehreren API-Instanzen muss das in die Datenbank oder einen gemeinsamen Speicher
verlagert werden (siehe docs/security.md).
"""

import threading
import time
from collections import defaultdict, deque


class LoginRateLimiter:
    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, window_s: float, now: float) -> deque[float]:
        q = self._failures[key]
        while q and now - q[0] > window_s:
            q.popleft()
        return q

    def is_blocked(self, key: str, max_failures: int, window_s: float) -> bool:
        with self._lock:
            return len(self._prune(key, window_s, time.monotonic())) >= max_failures

    def register_failure(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._failures.clear()
            else:
                self._failures.pop(key, None)


login_limiter = LoginRateLimiter()
