"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""
import heapq
import itertools

_MISSING = object()


class MinPQ:
    """Min-priority queue implemented on top of a binary heap.

    Usage:
        ``insert(key)`` stores a single item whose key is the item itself;
        ``insert(priority, value)`` stores ``value`` with the given priority.
        ``del_min()`` removes and returns the item with the smallest priority
        (the value, or the key when no separate value was given).
        ``pop_with_priority()`` removes and returns ``(priority, value)``.

    Insertion and removal of the minimum are O(log n). A monotonically
    increasing sequence number breaks ties so that values never need to be
    comparable with each other.
    """

    def __init__(self, initial_capacity=16):
        self._heap = []
        self._sequence = itertools.count()
        self._initial_capacity = max(1, int(initial_capacity))
        self._max_size = 0

    def insert(self, key, value=_MISSING):
        """Insert an item. Without ``value``, the key itself is the item."""
        if value is _MISSING:
            priority, item = key, key
        else:
            priority, item = key, value
        heapq.heappush(self._heap, (priority, next(self._sequence), item))
        if len(self._heap) > self._max_size:
            self._max_size = len(self._heap)

    def pop_with_priority(self):
        """Remove and return ``(priority, value)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("Priority queue underflow")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        _, item = self.pop_with_priority()
        return item

    def min(self):
        """Return the item with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("Priority queue is empty")
        return self._heap[0][2]

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("Priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """True when the queue holds no elements."""
        return not self._heap

    @property
    def size(self):
        """Number of elements currently stored."""
        return len(self._heap)

    @property
    def heap_capacity(self):
        """Largest number of elements the heap has held (its capacity footprint)."""
        return max(self._initial_capacity, self._max_size)
