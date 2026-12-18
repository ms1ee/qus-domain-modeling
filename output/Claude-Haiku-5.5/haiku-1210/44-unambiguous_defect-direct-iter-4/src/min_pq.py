"""Binary min-heap priority queue used by Dijkstra's algorithm.

Each insertion receives a sequence number so that equal keys are dequeued in
FIFO order and values are never compared directly.
"""


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Insertion and removal run in O(log n) time, which gives Dijkstra's
    algorithm its O((V + E) log V) complexity.
    """

    def __init__(self):
        self._heap = []  # entries: (key, sequence, value)
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def size(self):
        """Number of stored entries."""
        return len(self._heap)

    def is_empty(self):
        """Return True when the queue holds no entries."""
        return not self._heap

    def insert(self, key, value):
        """Add ``value`` with priority ``key``."""
        self._heap.append((key, self._seq, value))
        self._seq += 1
        self._swim(len(self._heap) - 1)

    def peek(self):
        """Return (key, value) of the minimum entry without removing it."""
        if not self._heap:
            raise IndexError("peek from an empty priority queue")
        key, _, value = self._heap[0]
        return key, value

    def del_min(self):
        """Remove and return (key, value) of the minimum entry."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    # ----- heap helpers ---------------------------------------------------
    def _less(self, i, j):
        a = self._heap[i]
        b = self._heap[j]
        if a[0] < b[0]:
            return True
        if b[0] < a[0]:
            return False
        return a[1] < b[1]

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k):
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            right = child + 1
            if right < n and self._less(right, child):
                child = right
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child
