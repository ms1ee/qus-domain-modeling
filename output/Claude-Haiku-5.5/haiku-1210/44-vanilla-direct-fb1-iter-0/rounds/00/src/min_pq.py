"""Binary min-heap priority queue used by Dijkstra's algorithm.

Operations insert and del_min run in O(log n), which gives the overall
O((V + E) log V) complexity of Dijkstra's algorithm when used with an
adjacency list graph.
"""


class MinPQ:
    """Binary min-heap keyed by comparable keys (for example, tuples of numbers).

    Entries are stored as ``(key, sequence, value)``. The monotonically
    increasing sequence number breaks ties between equal keys in insertion
    order and guarantees that values themselves are never compared, so any
    object can be used as a value.
    """

    def __init__(self):
        self._heap = []
        self._seq = 0

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        self._heap.append((key, self._seq, value))
        self._seq += 1
        self._swim(len(self._heap) - 1)

    def del_min(self):
        """Remove and return the ``(key, value)`` pair with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue underflow")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def min_key(self):
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._heap

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def __bool__(self):
        return bool(self._heap)

    # ----- heap helpers ----------------------------------------------------

    def _less(self, i, j):
        """Return True if the entry at index ``i`` has higher priority than at ``j``."""
        a = self._heap[i]
        b = self._heap[j]
        if a[0] != b[0]:
            return a[0] < b[0]
        return a[1] < b[1]

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        """Move the entry at index ``k`` up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the entry at index ``k`` down until the heap property holds."""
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
