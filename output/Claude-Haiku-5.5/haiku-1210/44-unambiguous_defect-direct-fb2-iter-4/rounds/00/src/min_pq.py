"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

import heapq
import itertools


class MinPQ:
    """Minimum priority queue backed by ``heapq``.

    Items with equal keys are dequeued in insertion order, and the stored
    values are never compared, so arbitrary (non-orderable) values are fine.
    Insertion and removal both cost O(log n).
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the ``(key, value)`` pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def peek(self):
        """Return the smallest ``(key, value)`` pair without removing it."""
        if not self._heap:
            raise IndexError("peek from an empty priority queue")
        key, _, value = self._heap[0]
        return key, value

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
