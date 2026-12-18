"""Binary min-heap priority queue used by Dijkstra's algorithm."""


class MinPQ:
    """Minimum priority queue implemented as a binary heap.

    Each element is a (key, item) pair; ``del_min`` returns the pair with the
    smallest key. Insertion and removal take O(log n) time, which gives the
    O((V+E) log V) complexity of Dijkstra's algorithm.
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def __len__(self) -> int:
        return len(self._keys)

    def is_empty(self) -> bool:
        return not self._keys

    def min_key(self):
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        return self._keys[0]

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        min_key, min_item = self._keys[0], self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sink(0)
        return min_key, min_item

    # ----- heap helpers ----------------------------------------------------
    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k):
        """Move element at index k up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        """Move element at index k down until the heap property holds."""
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[k] <= self._keys[child]:
                break
            self._swap(k, child)
            k = child
