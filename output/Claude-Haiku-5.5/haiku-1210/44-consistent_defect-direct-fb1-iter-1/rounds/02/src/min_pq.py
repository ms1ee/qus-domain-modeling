"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

import heapq
import itertools


class MinPQ:
    """Min priority queue implemented on top of ``heapq``.

    Items are stored as (key, sequence, value) triples so that values never
    need to be comparable and ties are broken by insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def min(self):
        """Return (key, value) of the smallest item without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = self._heap[0]
        return key, value

    def del_min(self):
        """Remove and return (key, value) of the smallest item."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
