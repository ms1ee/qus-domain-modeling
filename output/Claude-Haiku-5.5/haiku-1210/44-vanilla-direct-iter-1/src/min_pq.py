"""Binary min-heap priority queue used by Dijkstra's algorithm.

Each entry is stored as (key, sequence_number, item). The sequence number
guarantees a stable, total order so items themselves never need to be
comparable.
"""


class MinPQ:
    """Minimum priority queue implemented as an array-based binary heap.

    Insertion and removal of the minimum both run in O(log n) time.
    """

    def __init__(self):
        self._heap = []
        self._counter = 0

    def __len__(self):
        return len(self._heap)

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue has no entries."""
        return not self._heap

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._heap.append((key, self._counter, item))
        self._counter += 1
        self._sift_up(len(self._heap) - 1)

    def del_min(self):
        """Remove and return the item with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[2]

    def _less(self, i, j):
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k):
        n = len(self._heap)
        while True:
            left = 2 * k + 1
            if left >= n:
                break
            child = left
            right = left + 1
            if right < n and self._less(right, left):
                child = right
            if self._less(child, k):
                self._swap(child, k)
                k = child
            else:
                break
