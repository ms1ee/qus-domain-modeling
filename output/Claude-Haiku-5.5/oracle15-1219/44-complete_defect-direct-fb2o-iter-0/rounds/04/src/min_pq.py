"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""


class MinPQ:
    """A minimum priority queue implemented as an explicit binary heap.

    Each entry is a (key, item) pair. Items are ordered only by their keys, so
    items do not need to be comparable. Insertion and removal of the minimum run
    in O(log n) time.
    """

    def __init__(self):
        self._keys = []
        self._items = []

    def __len__(self):
        return len(self._keys)

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._keys)

    def is_empty(self):
        """Return True if the queue contains no entries."""
        return not self._keys

    def min_key(self):
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def min_item(self):
        """Return the item associated with the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._items:
            raise IndexError("priority queue is empty")
        return self._items[0]

    def insert(self, key, item):
        """Insert an item with the given key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._keys:
            raise IndexError("priority queue underflow")
        key, item = self._keys[0], self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sink(0)
        return key, item

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k):
        """Move the entry at index k up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the entry at index k down until the heap property holds."""
        n = len(self._keys)
        while True:
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self._keys[left] < self._keys[smallest]:
                smallest = left
            if right < n and self._keys[right] < self._keys[smallest]:
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest
