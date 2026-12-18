"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""
from __future__ import annotations

import heapq
import itertools
from typing import Any, Tuple


class MinPQ:
    """Minimum priority queue backed by a binary heap.

    Insertion and removal of the minimum run in O(log n). A monotonically
    increasing counter is stored with each entry so that values are never
    compared directly, and ties are broken by insertion order.
    """

    def __init__(self) -> None:
        self._heap: list = []
        self._counter = itertools.count()

    def insert(self, key: Any, value: Any) -> None:
        """Insert ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return the (key, value) pair with the smallest key."""
        if not self._heap:
            raise IndexError("del_min() called on an empty priority queue")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key() called on an empty priority queue")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    def size(self) -> int:
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)
