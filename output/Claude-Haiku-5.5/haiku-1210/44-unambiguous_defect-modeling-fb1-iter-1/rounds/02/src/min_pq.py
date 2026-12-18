"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""
import heapq
import itertools


class MinPQ:
    """Min-priority queue implemented on top of a binary heap.

    Insertion and removal of the minimum are O(log n). A monotonically
    increasing sequence number breaks ties so that values never need to be
    comparable with each other.
    """

    def __init__(self, initial_capacity=16):
        self._heap = []
        self._sequence = itertools.count()
        self._initial_capacity = max(1, int(initial_capacity))
        self._max_size = 0

    def insert(self, priority, value):
        """Insert ``value`` with the given ``priority``."""
        heapq.heappush(self._heap, (priority, next(self._sequence), value))
        if len(self._heap) > self._max_size:
            self._max_size = len(self._heap)

    def del_min(self):
        """Remove and return ``(priority, value)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("Priority queue underflow")
        priority, _, value = heapq.heappop(self._heap)
        return priority, value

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
