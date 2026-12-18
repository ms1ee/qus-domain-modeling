"""Priority queue based on an explicit binary min-heap.

Used by Dijkstra's algorithm to obtain O((V+E) log V) running time.
"""


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Items are stored as ``(key, value)`` pairs. Keys must be comparable with
    each other. An insertion sequence number is used as a tie-breaker so that
    values never need to be comparable.
    """

    def __init__(self):
        # Each heap entry is a tuple (key, sequence_number, value).
        self._heap = []
        self._seq = 0

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        self._heap.append((key, self._seq, value))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return the ``(key, value)`` pair with the smallest key."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        heap = self._heap
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def _less(self, i, j):
        """Compare heap entries i and j by (key, sequence number)."""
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
            right = left + 1
            smallest = k
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest
