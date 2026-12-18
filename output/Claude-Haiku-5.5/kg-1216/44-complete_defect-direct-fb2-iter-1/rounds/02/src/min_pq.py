"""Minimum priority queue implemented as an array-based binary heap."""


class MinPQ:
    """Min priority queue storing (key, value) pairs.

    The entry with the smallest key is kept at the root of the heap, so
    insert and del_min both run in O(log n) time. This is the priority queue
    used by Dijkstra's algorithm to reach O((V + E) log V) overall complexity.
    """

    def __init__(self):
        self._keys = []
        self._values = []

    def insert(self, key, value):
        """Add a value with the given priority key."""
        self._keys.append(key)
        self._values.append(value)
        self._swim(len(self._keys) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        self._check_not_empty()
        return self._keys[0]

    def min_value(self):
        """Return the value associated with the smallest key without removing it."""
        self._check_not_empty()
        return self._values[0]

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key."""
        self._check_not_empty()
        key = self._keys[0]
        value = self._values[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._values.pop()
        if self._keys:
            self._sink(0)
        return key, value

    def is_empty(self):
        """Return True when the queue holds no elements."""
        return not self._keys

    def size(self):
        """Return the number of elements in the queue."""
        return len(self._keys)

    def __len__(self):
        return len(self._keys)

    # ----- heap helpers -----

    def _check_not_empty(self):
        if not self._keys:
            raise IndexError("priority queue is empty")

    def _less(self, i, j):
        return self._keys[i] < self._keys[j]

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._values[i], self._values[j] = self._values[j], self._values[i]

    def _swim(self, index):
        """Move the element at index up until the heap property holds."""
        while index > 0:
            parent = (index - 1) // 2
            if self._less(index, parent):
                self._swap(index, parent)
                index = parent
            else:
                break

    def _sink(self, index):
        """Move the element at index down until the heap property holds."""
        size = len(self._keys)
        while True:
            child = 2 * index + 1
            if child >= size:
                break
            if child + 1 < size and self._less(child + 1, child):
                child += 1
            if self._less(child, index):
                self._swap(index, child)
                index = child
            else:
                break
