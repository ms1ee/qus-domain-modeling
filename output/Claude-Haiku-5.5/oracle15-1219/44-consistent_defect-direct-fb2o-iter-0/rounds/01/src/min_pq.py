"""Binary min-heap priority queue used by Dijkstra's algorithm.

Entries are stored as [key, sequence_number, item]. The sequence number makes
the ordering stable and avoids comparing items when keys are equal.
"""


class MinPQ:
    """Minimum priority queue implemented as a binary heap.

    Operations insert and del_min run in O(log n) time.
    """

    def __init__(self):
        self._heap = []
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue has no entries."""
        return not self._heap

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._heap)

    def min(self):
        """Return (key, item) with the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("MinPQ is empty")
        key, _, item = self._heap[0]
        return key, item

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._heap.append((key, self._seq, item))
        self._seq += 1
        self._swim(len(self._heap) - 1)

    def del_min(self):
        """Remove and return (key, item) with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("MinPQ is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i, j):
        """Return True if the entry at index i has higher priority than at index j."""
        a = self._heap[i]
        b = self._heap[j]
        if a[0] != b[0]:
            return a[0] < b[0]
        return a[1] < b[1]

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        """Move the entry at index k up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k):
        """Move the entry at index k down until the heap property holds."""
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child
