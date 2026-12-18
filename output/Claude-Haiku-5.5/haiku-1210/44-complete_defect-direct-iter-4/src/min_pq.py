"""Binary min-heap priority queue used by Dijkstra's algorithm."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class MinPQ(Generic[K, V]):
    """Min-priority queue backed by a binary heap.

    Entries are stored as (key, sequence, value) triples. The insertion sequence
    number breaks ties between equal keys, so values never have to be comparable.
    Insert and delete-min both run in O(log n).
    """

    def __init__(self) -> None:
        self._heap: list[tuple[Any, int, Any]] = []
        self._sequence = 0

    def insert(self, key: K, value: V) -> None:
        """Insert a value with the given priority key."""
        self._heap.append((key, self._sequence, value))
        self._sequence += 1
        self._sift_up(len(self._heap) - 1)

    def del_min(self) -> tuple[K, V]:
        """Remove and return the (key, value) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min() called on an empty priority queue")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def min_key(self) -> K:
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("min_key() called on an empty priority queue")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue holds no entries."""
        return not self._heap

    def size(self) -> int:
        """Return the number of entries in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)

    def _less(self, i: int, j: int) -> bool:
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, index: int) -> None:
        while index > 0:
            parent = (index - 1) // 2
            if self._less(index, parent):
                self._swap(index, parent)
                index = parent
            else:
                break

    def _sift_down(self, index: int) -> None:
        size = len(self._heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < size and self._less(left, smallest):
                smallest = left
            if right < size and self._less(right, smallest):
                smallest = right
            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest
