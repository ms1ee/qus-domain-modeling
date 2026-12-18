"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

from __future__ import annotations

import heapq
import itertools
from typing import Any, Tuple


class MinPQ:
    """A minimum priority queue backed by ``heapq``.

    Push and pop operations run in O(log n) time, which gives Dijkstra's
    algorithm an overall complexity of O((V + E) log V).
    Entries with equal keys are served in insertion order, and the item
    itself is never compared.
    """

    def __init__(self) -> None:
        self._heap: list = []
        self._counter = itertools.count()

    def push(self, key: Any, item: Any) -> None:
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def pop(self) -> Tuple[Any, Any]:
        """Remove and return the ``(key, item)`` pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def peek(self) -> Tuple[Any, Any]:
        """Return the ``(key, item)`` pair with the smallest key without removing it."""
        key, _, item = self._heap[0]
        return key, item

    def is_empty(self) -> bool:
        """Return True if the queue contains no entries."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)
