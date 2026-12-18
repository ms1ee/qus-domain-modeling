"""
Min-priority queue backed by a binary heap.

Used by Dijkstra's algorithm to obtain the next vertex with the smallest
tentative distance in O(log n) time, giving the overall O((V+E) log V)
complexity when combined with lazy insertion.
"""

import heapq
import itertools


class MinPQ:
    """Binary min-heap priority queue.

    Items with equal priorities are returned in insertion order thanks to a
    monotonically increasing tie-breaker, so items themselves never need to be
    comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert ``item`` with the given ``priority``."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue underflow")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min(self):
        """Return ``(priority, item)`` with the smallest priority without removal.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
