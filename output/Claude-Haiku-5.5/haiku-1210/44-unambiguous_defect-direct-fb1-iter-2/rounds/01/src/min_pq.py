"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

import heapq
import itertools
from typing import Any, Tuple


class MinPQ:
    """A minimum priority queue backed by a binary heap (heapq).

    Insertion and removal of the minimum run in O(log n). Items with equal keys
    are returned in insertion order thanks to a monotonically increasing counter,
    which also guarantees that items themselves are never compared.
    """

    def __init__(self) -> None:
        self._heap: list = []
        self._counter = itertools.count()

    def insert(self, key: Any, item: Any) -> None:
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min_key(self) -> Any:
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def min(self) -> Any:
        """Alias of ``min_key``."""
        return self.min_key()

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return the ``(key, item)`` pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def delMin(self) -> Tuple[Any, Any]:
        """Alias of ``del_min``."""
        return self.del_min()

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def isEmpty(self) -> bool:
        """Alias of ``is_empty``."""
        return self.is_empty()

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)
