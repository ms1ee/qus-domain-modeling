"""Indexed binary min-heap priority queue used by Dijkstra's algorithm.

Items are integers in ``[0, max_n)``. Each item appears at most once and
its key can be decreased in O(log V) time, giving an overall Dijkstra
complexity of O((V + E) log V).
"""

from __future__ import annotations

from typing import Any


class MinPQ:
    """Indexed min priority queue backed by a binary heap."""

    def __init__(self, max_n: int) -> None:
        if max_n < 0:
            raise ValueError("max_n must be non-negative")
        self._max_n = max_n
        self._n = 0
        self._pq: list[int] = [-1] * (max_n + 1)   # heap position -> item
        self._qp: list[int] = [-1] * max_n         # item -> heap position
        self._keys: list[Any] = [None] * max_n     # item -> key

    def _check(self, item: int) -> None:
        if not 0 <= item < self._max_n:
            raise IndexError(f"Item {item} is out of range [0, {self._max_n})")

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return self._n == 0

    def size(self) -> int:
        """Return the number of items in the queue."""
        return self._n

    def contains(self, item: int) -> bool:
        """Return True if ``item`` is currently in the queue."""
        self._check(item)
        return self._qp[item] != -1

    def insert(self, item: int, key: Any) -> None:
        """Insert ``item`` with priority ``key``."""
        self._check(item)
        if self.contains(item):
            raise ValueError(f"Item {item} is already in the queue")
        self._n += 1
        self._qp[item] = self._n
        self._pq[self._n] = item
        self._keys[item] = key
        self._swim(self._n)

    def min_item(self) -> int:
        """Return the item with the smallest key without removing it."""
        if self._n == 0:
            raise IndexError("Priority queue underflow")
        return self._pq[1]

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if self._n == 0:
            raise IndexError("Priority queue underflow")
        return self._keys[self._pq[1]]

    def get_key(self, item: int) -> Any:
        """Return the key associated with ``item``."""
        if not self.contains(item):
            raise KeyError(f"Item {item} is not in the queue")
        return self._keys[item]

    def del_min(self) -> int:
        """Remove and return the item with the smallest key."""
        if self._n == 0:
            raise IndexError("Priority queue underflow")
        min_item = self._pq[1]
        self._exch(1, self._n)
        self._n -= 1
        self._sink(1)
        self._qp[min_item] = -1
        self._keys[min_item] = None
        self._pq[self._n + 1] = -1
        return min_item

    def decrease_key(self, item: int, key: Any) -> None:
        """Lower the key of ``item`` to ``key``; the new key must be smaller."""
        if not self.contains(item):
            raise KeyError(f"Item {item} is not in the queue")
        if not key < self._keys[item]:
            raise ValueError("New key must be strictly smaller than the current key")
        self._keys[item] = key
        self._swim(self._qp[item])

    # ------------------------------------------------------------------
    # Heap helpers
    # ------------------------------------------------------------------
    def _greater(self, i: int, j: int) -> bool:
        return self._keys[self._pq[i]] > self._keys[self._pq[j]]

    def _exch(self, i: int, j: int) -> None:
        self._pq[i], self._pq[j] = self._pq[j], self._pq[i]
        self._qp[self._pq[i]] = i
        self._qp[self._pq[j]] = j

    def _swim(self, k: int) -> None:
        while k > 1 and self._greater(k // 2, k):
            self._exch(k, k // 2)
            k //= 2

    def _sink(self, k: int) -> None:
        while 2 * k <= self._n:
            j = 2 * k
            if j < self._n and self._greater(j, j + 1):
                j += 1
            if not self._greater(k, j):
                break
            self._exch(k, j)
            k = j
