"""
Binary-heap based minimum priority queue used by Dijkstra's algorithm.

The implementation uses lazy deletion: stale entries are skipped by the
caller, which keeps every operation at O(log n).
"""

import heapq
import itertools


class MinPQ:
    """Minimum priority queue ordered by key."""

    def __init__(self):
        self._heap = []
        # Tie-breaker so that values never need to be comparable.
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """
        Remove and return the (key, value) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._heap

    def __len__(self):
        return len(self._heap)
