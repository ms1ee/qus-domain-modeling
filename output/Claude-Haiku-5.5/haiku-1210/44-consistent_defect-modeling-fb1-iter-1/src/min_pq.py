"""
Binary-heap based minimum priority queue used by Dijkstra's algorithm.

Items are inserted with a comparable key. A monotonically increasing sequence
number is stored alongside each entry so that items themselves never need to
be comparable and ties are resolved in insertion order.
"""

import heapq
import itertools


class MinPQ:
    """Minimum priority queue implemented on top of ``heapq``.

    Insertion and removal of the minimum both run in O(log n) time.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min(self):
        """Return ``(key, item)`` of the minimum entry without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("min() called on an empty priority queue")
        key, _, item = self._heap[0]
        return key, item

    def del_min(self):
        """Remove and return ``(key, item)`` of the minimum entry.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min() called on an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def delMin(self):
        """Alias of ``del_min`` (Sedgewick-style naming)."""
        return self.del_min()

    def is_empty(self):
        """Return True if the queue contains no items."""
        return not self._heap

    def isEmpty(self):
        """Alias of ``is_empty`` (Sedgewick-style naming)."""
        return self.is_empty()

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
