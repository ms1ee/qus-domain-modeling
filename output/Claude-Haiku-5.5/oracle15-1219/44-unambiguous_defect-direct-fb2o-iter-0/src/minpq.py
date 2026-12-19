"""Binary-heap based minimum priority queue.

This module provides the ``MinPQ`` class used by the Dijkstra implementation.
Every operation runs in O(log n) time, which gives Dijkstra's algorithm its
O((V + E) log V) complexity. Entries with equal priority are returned in
insertion order, which keeps path results deterministic.
"""


class MinPQ:
    """A min-priority queue implemented as a binary heap.

    Items are stored together with their priority and an insertion counter.
    The counter guarantees that items themselves are never compared, so any
    hashable or non-comparable item type can be stored safely.
    """

    def __init__(self):
        # Each heap entry is a tuple: (priority, insertion_counter, item).
        self._heap = []
        self._counter = 0

    def insert(self, priority, item):
        """Add an item with the given priority to the queue."""
        self._heap.append((priority, self._counter, item))
        self._counter += 1
        self._swim(len(self._heap) - 1)

    def del_min(self):
        """Remove and return a ``(priority, item)`` pair with the smallest priority.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("MinPQ is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def min_priority(self):
        """Return the smallest priority without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue contains no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def __bool__(self):
        return bool(self._heap)

    # ------------------------------------------------------------------
    # Heap maintenance helpers
    # ------------------------------------------------------------------
    def _less(self, i, j):
        """Compare heap entries at positions i and j by (priority, counter)."""
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        """Move the entry at index k up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k):
        """Move the entry at index k down until the heap property holds."""
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child
