"""
Binary-heap based minimum priority queue.

Used by the Dijkstra implementation in ``pathfinding`` so that the overall
complexity of the shortest-path search is O((V + E) log V).
"""

import heapq
import itertools


class MinPQ:
    """A minimum priority queue backed by ``heapq``.

    Items with equal priority are returned in insertion order, which keeps
    the behaviour deterministic and avoids comparing the items themselves.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert ``item`` with the given ``priority``."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return the ``(priority, item)`` pair with the smallest priority.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min(self):
        """Return the ``(priority, item)`` pair with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("min from an empty priority queue")
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self):
        """Return True if the queue contains no items."""
        return not self._heap

    def size(self):
        """Return the number of items currently in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
