"""
Binary-heap based minimum priority queue used by Dijkstra's algorithm.

Each entry is a (key, value) pair. Keys must be mutually comparable.
Insertion and removal of the minimum both run in O(log n).
"""


class MinPQ:
    """Min priority queue implemented as an array-based binary heap."""

    def __init__(self):
        self._keys = []
        self._values = []

    def __len__(self):
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue has no entries."""
        return not self._keys

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._keys)

    def insert(self, key, value):
        """Insert a (key, value) pair. O(log n)."""
        self._keys.append(key)
        self._values.append(value)
        self._swim(len(self._keys) - 1)

    def min_key(self):
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if self.is_empty():
            raise IndexError("min_key() called on an empty priority queue")
        return self._keys[0]

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if self.is_empty():
            raise IndexError("del_min() called on an empty priority queue")
        top_key = self._keys[0]
        top_value = self._values[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._values.pop()
        if self._keys:
            self._sink(0)
        return top_key, top_value

    def _greater(self, i, j):
        return self._keys[i] > self._keys[j]

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._values[i], self._values[j] = self._values[j], self._values[i]

    def _swim(self, k):
        """Move the element at index k up the heap until heap order holds."""
        while k > 0:
            parent = (k - 1) // 2
            if not self._greater(parent, k):
                break
            self._swap(parent, k)
            k = parent

    def _sink(self, k):
        """Move the element at index k down the heap until heap order holds."""
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._greater(child, child + 1):
                child += 1
            if not self._greater(k, child):
                break
            self._swap(k, child)
            k = child
