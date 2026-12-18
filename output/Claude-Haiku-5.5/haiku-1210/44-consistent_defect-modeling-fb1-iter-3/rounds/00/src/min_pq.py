"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

import heapq
import itertools


class MinPQ:
    """Min priority queue with O(log n) insert and delete-min.

    Entries with equal keys are served in insertion order, and values are never
    compared, so arbitrary (unorderable) values can be stored safely.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return (key, value) with the smallest key.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._heap

    def __len__(self):
        return len(self._heap)
