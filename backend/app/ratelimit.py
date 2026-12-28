"""Tiny in-memory sliding-window limiter. Fine for one process; use Redis for several workers."""
import time
from collections import defaultdict, deque

_hits = defaultdict(deque)


def allow(key, limit=30, window=60):
    now = time.time()
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


def reset():
    _hits.clear()
