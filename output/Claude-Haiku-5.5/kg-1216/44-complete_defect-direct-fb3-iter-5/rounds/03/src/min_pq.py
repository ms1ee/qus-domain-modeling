"""Heap-based minimum priority queue used by Dijkstra's algorithm.

Items are stored in a binary heap (``heapq``). Priorities may be any
comparable values (numbers or tuples). A monotonically increasing counter
breaks ties so that items themselves never need to be comparable.

Dijkstra's algorithm using this queue with lazy deletion runs in
O((V + E) log V) time.
"""

from __future__ import annotations

import heapq
import itertools
from typing import Any


class MinPQ:
    """Min priority queue backed by a binary heap."""

    def __init__(self) -> None:
        self._heap: list[tuple[Any, int, Any]] = []
        self._counter = itertools.count()

    def push(self, priority: Any, item: Any) -> None:
        """Insert ``item`` with the given ``priority``."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def pop(self) -> tuple[Any, Any]:
        """Remove and return the ``(priority, item)`` pair with smallest priority.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("pop from an empty MinPQ")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def peek(self) -> tuple[Any, Any]:
        """Return the ``(priority, item)`` pair with smallest priority without removing it."""
        if not self._heap:
            raise IndexError("peek from an empty MinPQ")
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)
