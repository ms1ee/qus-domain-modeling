"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

import heapq
import itertools


class MinPQ:
    """Min priority queue backed by ``heapq`` (binary heap).

    Items with equal priority are dequeued in insertion order; items are never
    compared directly, which allows arbitrary (unorderable) payloads.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert ``item`` with the given ``priority`` in O(log n)."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def size(self):
        """Number of items currently in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
