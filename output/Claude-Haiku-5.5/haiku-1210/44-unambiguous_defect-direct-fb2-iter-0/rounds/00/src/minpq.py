"""
Binary-heap based minimum priority queue used by Dijkstra's algorithm.

Items are stored together with a monotonically increasing sequence number so
that entries with equal keys are never compared on their items (which may not
be orderable). Decrease-key is implemented lazily: callers insert a new entry
with the improved key and skip stale entries when they are removed.
"""

import heapq
import itertools


class MinPQ:
    """Minimum priority queue backed by a binary heap.

    Insert and delete-min run in O(log n) time.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the ``(key, item)`` pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_item from an empty priority queue")
        return self._heap[0][2]

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._heap

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
