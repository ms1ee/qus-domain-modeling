"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""

import heapq
import itertools


class MinPQ:
    """Minimum priority queue implemented on top of a binary heap.

    Items with equal keys are returned in insertion order. A monotonically
    increasing counter is stored with each entry so that items themselves
    never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key. O(log n)."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key. O(log n).

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue contains no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    # Sedgewick-style aliases.
    def insert_item(self, key, item):
        """Alias of insert()."""
        self.insert(key, item)

    def delMin(self):
        """Alias of del_min()."""
        return self.del_min()

    def min(self):
        """Alias of min_key()."""
        return self.min_key()

    def isEmpty(self):
        """Alias of is_empty()."""
        return self.is_empty()

    def __len__(self):
        return len(self._heap)
