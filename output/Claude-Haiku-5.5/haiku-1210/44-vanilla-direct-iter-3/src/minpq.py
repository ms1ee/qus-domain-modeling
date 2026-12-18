"""Binary-heap based minimum priority queue used by Dijkstra's algorithm."""
import heapq
import itertools


class MinPQ:
    """Min priority queue backed by a binary heap (heapq).

    Items with equal keys are returned in insertion order. The queue uses
    lazy deletion: decreasing a key is done by inserting the item again, and
    callers skip stale entries. Insert and delete-min are O(log n).
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given comparable key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of entries currently stored."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)
