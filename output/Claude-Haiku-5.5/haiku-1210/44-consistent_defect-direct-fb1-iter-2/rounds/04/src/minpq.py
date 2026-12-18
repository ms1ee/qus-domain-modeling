"""Binary min-priority queue used by Dijkstra's algorithm.

Items are stored as ``(priority, item)`` pairs; only priorities are compared,
so items do not need to be orderable.
"""


class MinPQ:
    """Min-heap based priority queue with O(log n) insert and delete-min."""

    def __init__(self):
        # Index 0 is unused so that the heap is 1-indexed.
        self._heap = [None]
        self._size = 0

    def __len__(self):
        return self._size

    def is_empty(self):
        """Return True if the queue holds no elements."""
        return self._size == 0

    def size(self):
        """Return the number of elements in the queue."""
        return self._size

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        self._heap.append((priority, item))
        self._size += 1
        self._swim(self._size)

    def min(self):
        """Return the ``(priority, item)`` pair with the smallest priority."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        return self._heap[1]

    def del_min(self):
        """Remove and return the ``(priority, item)`` pair with the smallest priority."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        top = self._heap[1]
        last = self._heap.pop()
        self._size -= 1
        if self._size > 0:
            self._heap[1] = last
            self._sink(1)
        return top

    # ----- heap helpers -------------------------------------------------

    def _greater(self, i, j):
        return self._heap[i][0] > self._heap[j][0]

    def _exch(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        """Move the element at index k up until heap order holds."""
        while k > 1 and self._greater(k // 2, k):
            self._exch(k // 2, k)
            k //= 2

    def _sink(self, k):
        """Move the element at index k down until heap order holds."""
        while 2 * k <= self._size:
            j = 2 * k
            if j < self._size and self._greater(j, j + 1):
                j += 1
            if not self._greater(k, j):
                break
            self._exch(k, j)
            k = j
