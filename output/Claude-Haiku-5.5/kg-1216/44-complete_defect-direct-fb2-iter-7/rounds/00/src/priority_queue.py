"""Binary min-heap priority queue used by Dijkstra's shortest path algorithm.

The queue stores (key, item) pairs. Ordering is determined solely by the key,
so items do not need to be comparable. Insert and delete-min run in O(log n),
which gives Dijkstra's algorithm its O((V + E) log V) bound.
"""


class MinPQ:
    """A binary min-heap keyed by comparable keys."""

    def __init__(self):
        # Parallel arrays: _keys[i] is the priority of _items[i].
        self._keys = []
        self._items = []

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key.

        Raises:
            IndexError: if the queue is empty.
        """
        if self.is_empty():
            raise IndexError("priority queue underflow: queue is empty")
        min_key = self._keys[0]
        min_item = self._items[0]
        last_key = self._keys.pop()
        last_item = self._items.pop()
        if self._keys:
            self._keys[0] = last_key
            self._items[0] = last_item
            self._sink(0)
        return min_key, min_item

    def min_key(self):
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._items[0]

    def is_empty(self):
        """Return True when the queue holds no elements."""
        return not self._keys

    def size(self):
        """Return the number of elements in the queue."""
        return len(self._keys)

    def __len__(self):
        return len(self._keys)

    # ----- internal heap maintenance -------------------------------------

    def _swap(self, i, j):
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k):
        """Move the element at index k up until heap order holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the element at index k down until heap order holds."""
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
