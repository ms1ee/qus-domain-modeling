"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

from __future__ import annotations

import heapq
import itertools
from typing import Any, Iterable


class MinPQ:
    """A minimum priority queue backed by a binary heap.

    Items are stored as (key, item) pairs. A monotonically increasing counter
    is used as a tie-breaker so that items themselves never need to be
    comparable. Insertions and removals run in O(log n) time, which gives
    Dijkstra's algorithm its O((V+E) log V) bound when decrease-key is
    implemented by lazy re-insertion.
    """

    def __init__(self, pairs: Iterable[tuple[float, Any]] | None = None) -> None:
        self._heap: list[tuple[float, int, Any]] = []
        self._counter = itertools.count()
        if pairs is not None:
            for key, item in pairs:
                self.insert(key, item)

    def insert(self, key: float, item: Any) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self) -> tuple[float, Any]:
        """Remove and return the (key, item) pair with the smallest key.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min(self) -> tuple[float, Any]:
        """Return (without removing) the (key, item) pair with the smallest key.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = self._heap[0]
        return key, item

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)

    def __bool__(self) -> bool:
        return bool(self._heap)
