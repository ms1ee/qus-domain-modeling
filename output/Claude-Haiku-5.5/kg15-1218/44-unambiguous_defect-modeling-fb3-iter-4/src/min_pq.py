"""Indexed binary min-heap priority queue used by Dijkstra's algorithm."""


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Each item (any hashable key) appears at most once in the queue. The
    priority of an item already in the queue can be lowered in O(log n)
    with :meth:`decrease_key`, which gives Dijkstra's algorithm its
    O((V + E) log V) running time.
    """

    def __init__(self):
        self._items = []        # heap-ordered items
        self._priorities = []   # priorities, parallel to _items
        self._index = {}        # item -> position in the heap arrays

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._items

    def contains(self, item) -> bool:
        """Return True if ``item`` is currently in the queue."""
        return item in self._index

    def priority_of(self, item):
        """Return the current priority of ``item``.

        Raises:
            KeyError: If the item is not in the queue.
        """
        if item not in self._index:
            raise KeyError(item)
        return self._priorities[self._index[item]]

    def insert(self, item, priority) -> None:
        """Add a new item with the given priority.

        Raises:
            ValueError: If the item is already in the queue.
        """
        if item in self._index:
            raise ValueError("item already in queue; use decrease_key")
        self._items.append(item)
        self._priorities.append(priority)
        position = len(self._items) - 1
        self._index[item] = position
        self._sift_up(position)

    def decrease_key(self, item, priority) -> None:
        """Lower the priority of an existing item.

        Raises:
            KeyError: If the item is not in the queue.
            ValueError: If the new priority is larger than the current one.
        """
        if item not in self._index:
            raise KeyError(item)
        position = self._index[item]
        if priority > self._priorities[position]:
            raise ValueError("new priority is larger than current priority")
        self._priorities[position] = priority
        self._sift_up(position)

    def min_item(self):
        """Return ``(item, priority)`` with the smallest priority without removing it."""
        if not self._items:
            raise IndexError("priority queue is empty")
        return self._items[0], self._priorities[0]

    def del_min(self):
        """Remove and return ``(item, priority)`` with the smallest priority.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._items:
            raise IndexError("priority queue is empty")
        item = self._items[0]
        priority = self._priorities[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._items.pop()
        self._priorities.pop()
        del self._index[item]
        if self._items:
            self._sift_down(0)
        return item, priority

    # ------------------------------------------------------------------
    # Internal heap helpers
    # ------------------------------------------------------------------
    def _swap(self, i, j) -> None:
        """Swap heap positions i and j and keep the index map consistent."""
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._priorities[i], self._priorities[j] = self._priorities[j], self._priorities[i]
        self._index[self._items[i]] = i
        self._index[self._items[j]] = j

    def _sift_up(self, position: int) -> None:
        """Move the element at ``position`` up until heap order holds."""
        while position > 0:
            parent = (position - 1) // 2
            if self._priorities[position] < self._priorities[parent]:
                self._swap(position, parent)
                position = parent
            else:
                break

    def _sift_down(self, position: int) -> None:
        """Move the element at ``position`` down until heap order holds."""
        size = len(self._items)
        while True:
            left = 2 * position + 1
            right = left + 1
            smallest = position
            if left < size and self._priorities[left] < self._priorities[smallest]:
                smallest = left
            if right < size and self._priorities[right] < self._priorities[smallest]:
                smallest = right
            if smallest == position:
                break
            self._swap(position, smallest)
            position = smallest
