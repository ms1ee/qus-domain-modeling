"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

import heapq
import itertools


class MinPQ:
    """Minimum priority queue backed by a binary heap (heapq).

    Items are (key, value) pairs. Keys must be mutually comparable. A
    monotonically increasing counter breaks ties so that values never need
    to be comparable with each other.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert a value with the given priority key. O(log n)."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key. O(log n)."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min(self):
        """Return the (key, value) pair with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = self._heap[0]
        return key, value

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
