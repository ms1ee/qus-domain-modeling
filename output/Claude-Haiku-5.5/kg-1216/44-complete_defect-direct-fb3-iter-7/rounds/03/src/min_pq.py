"""Binary min-heap priority queue used by Dijkstra's algorithm.

Each insertion is stamped with a sequence number so that items with equal
priorities are dequeued in FIFO order and items themselves are never compared.
Insertion and removal both run in O(log n) time.
"""


class MinPQ:
    """A min-priority queue implemented as an array-based binary heap."""

    def __init__(self):
        self._heap = []      # entries: (priority, sequence, item)
        self._counter = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue contains no items."""
        return not self._heap

    def insert(self, priority, item):
        """Insert ``item`` with the given ``priority``."""
        self._heap.append((priority, self._counter, item))
        self._counter += 1
        self._swim(len(self._heap) - 1)

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("min_priority() called on an empty MinPQ")
        return self._heap[0][0]

    def min(self):
        """Return the item with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("min() called on an empty MinPQ")
        return self._heap[0][2]

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("del_min() called on an empty MinPQ")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    # ----- heap helpers ------------------------------------------------------
    def _less(self, i, j):
        a = self._heap[i]
        b = self._heap[j]
        if a[0] != b[0]:
            return a[0] < b[0]
        return a[1] < b[1]

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        """Move the element at index ``k`` up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the element at index ``k`` down until the heap property holds."""
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(child, k)
                k = child
            else:
                break
