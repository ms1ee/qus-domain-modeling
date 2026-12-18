"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""
import heapq
import itertools


class MinPQ:
    """A min priority queue backed by ``heapq``.

    Items with equal keys are dequeued in insertion order thanks to an
    internal sequence counter, which also keeps item comparison away from
    the (possibly non-comparable) payload objects.
    """

    def __init__(self, capacity=0):
        if capacity < 0:
            raise ValueError("capacity must be non-negative")
        self._capacity = capacity
        self._heap = []
        self._sequence = itertools.count()

    @property
    def capacity(self):
        """Capacity hint supplied at construction time."""
        return self._capacity

    @property
    def size(self):
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)

    def insert(self, key, item):
        """Insert ``item`` with priority ``key`` in O(log n)."""
        heapq.heappush(self._heap, (key, next(self._sequence), item))

    def min_key(self):
        """Return the smallest key without removing it."""
        self._ensure_not_empty()
        return self._heap[0][0]

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        self._ensure_not_empty()
        return self._heap[0][2]

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key in O(log n)."""
        self._ensure_not_empty()
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def _ensure_not_empty(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
