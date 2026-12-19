"""Indexed binary min-heap priority queue used by Dijkstra's algorithm.

Items are arbitrary hashable identifiers (station numbers in practice). Each
item appears at most once, and its key can be decreased in O(log V) time,
which keeps Dijkstra's algorithm at O((V + E) log V).
"""


class MinPQ:
    """Indexed binary min-heap keyed by comparable values."""

    def __init__(self):
        self._items = []   # heap-ordered items
        self._keys = []    # keys aligned with _items
        self._pos = {}     # item -> index in _items

    def __len__(self):
        return len(self._items)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._items

    def size(self):
        """Return the number of items in the queue."""
        return len(self._items)

    def contains(self, item):
        """Return True if ``item`` is currently in the queue."""
        return item in self._pos

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._items[0]

    def min_key(self):
        """Return the smallest key in the queue."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def key_of(self, item):
        """Return the key associated with ``item``."""
        return self._keys[self._pos[item]]

    def insert(self, item, key):
        """Insert a new item with the given key."""
        if item in self._pos:
            raise ValueError(f"item {item!r} is already in the queue")
        self._items.append(item)
        self._keys.append(key)
        index = len(self._items) - 1
        self._pos[item] = index
        self._swim(index)

    def decrease_key(self, item, key):
        """Lower the key of an item that is already in the queue."""
        index = self._pos[item]
        if key > self._keys[index]:
            raise ValueError("new key is larger than the current key")
        self._keys[index] = key
        self._swim(index)

    def delete_min(self):
        """Remove and return the item with the smallest key."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        item = self._items[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._keys.pop()
        del self._pos[item]
        if self._items:
            self._sink(0)
        return item

    # ----- heap helpers ---------------------------------------------------
    def _less(self, i, j):
        return self._keys[i] < self._keys[j]

    def _swap(self, i, j):
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._pos[self._items[i]] = i
        self._pos[self._items[j]] = j

    def _swim(self, k):
        """Move the element at index k up until heap order holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the element at index k down until heap order holds."""
        n = len(self._items)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(k, child)
                k = child
            else:
                break
