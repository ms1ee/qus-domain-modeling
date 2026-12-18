"""Binary min-heap priority queue used by Dijkstra's algorithm."""


class MinPQ:
    """Minimum priority queue implemented as an array-based binary heap.

    Entries are stored as ``(priority, sequence, item)`` tuples. The sequence
    number keeps insertion order for equal priorities and guarantees that items
    themselves are never compared. All operations run in O(log n).
    """

    def __init__(self):
        self._heap = []
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True when the queue holds no entries."""
        return not self._heap

    def min_priority(self):
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def insert(self, priority, item):
        """Insert ``item`` with the given priority."""
        self._heap.append((priority, self._seq, item))
        self._seq += 1
        self._swim(len(self._heap) - 1)

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        heap = self._heap
        if not heap:
            raise IndexError("priority queue underflow")
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sink(0)
        return top[0], top[2]

    # ----- heap maintenance ----------------------------------------------
    def _swim(self, k):
        heap = self._heap
        entry = heap[k]
        while k > 0:
            parent = (k - 1) >> 1
            if heap[parent][:2] <= entry[:2]:
                break
            heap[k] = heap[parent]
            k = parent
        heap[k] = entry

    def _sink(self, k):
        heap = self._heap
        n = len(heap)
        entry = heap[k]
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and heap[child + 1][:2] < heap[child][:2]:
                child += 1
            if entry[:2] <= heap[child][:2]:
                break
            heap[k] = heap[child]
            k = child
        heap[k] = entry
