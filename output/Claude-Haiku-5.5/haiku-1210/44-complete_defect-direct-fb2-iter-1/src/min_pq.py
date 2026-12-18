"""Binary-heap based min priority queue used by Dijkstra's algorithm."""

import heapq
import itertools


class MinPQ:
    """Min priority queue backed by a binary heap.

    Items with equal keys are dequeued in insertion order thanks to a
    monotonically increasing tie-breaking counter, so items themselves never
    need to be comparable. Insert and delete-min run in O(log n).
    """

    def __init__(self, items=None):
        """Create the queue, optionally seeded with (key, item) pairs."""
        self._heap = []
        self._counter = itertools.count()
        for key, item in (items or []):
            self.insert(key, item)

    def insert(self, key, item):
        """Add `item` with priority `key`."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min(self):
        """Return the (key, item) pair with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = self._heap[0]
        return key, item

    def is_empty(self) -> bool:
        """Return True if the queue contains no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
