"""Min priority queue implemented as an array-based binary heap."""

from __future__ import annotations

from typing import Any


class MinPQ:
    """Min-heap priority queue.

    Entries are ordered by key. Ties are resolved by insertion order, so the
    items themselves never need to be comparable. Insert and delete-min run in
    O(log n), which gives Dijkstra's algorithm its O((V+E) log V) bound.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[Any, int, Any]] = []
        self._counter = 0

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key."""
        self._heap.append((key, self._counter, item))
        self._counter += 1
        self._sift_up(len(self._heap) - 1)

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self) -> tuple[Any, Any]:
        """Remove and return the (key, item) pair with the smallest key."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def is_empty(self) -> bool:
        """Return True when the queue holds no entries."""
        return not self._heap

    def size(self) -> int:
        """Return the number of entries in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)

    def _less(self, i: int, j: int) -> bool:
        a = self._heap[i]
        b = self._heap[j]
        if a[0] != b[0]:
            return a[0] < b[0]
        return a[1] < b[1]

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
        n = len(self._heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest
