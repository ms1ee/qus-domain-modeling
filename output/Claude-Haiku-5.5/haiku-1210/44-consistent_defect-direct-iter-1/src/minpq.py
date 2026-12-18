"""Binary min-heap priority queue used by Dijkstra's algorithm."""


class MinPQ:
    """A minimum priority queue implemented as an array-based binary heap.

    Items must be mutually comparable with ``<``. Insertion and removal of the
    minimum both run in O(log n), which gives Dijkstra's algorithm its
    O((V+E) log V) complexity.
    """

    def __init__(self):
        self._heap = []

    def __len__(self):
        return len(self._heap)

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def min(self):
        """Return the smallest item without removing it."""
        if self.is_empty():
            raise IndexError("priority queue underflow")
        return self._heap[0]

    def insert(self, item):
        """Insert an item into the queue."""
        self._heap.append(item)
        self._swim(len(self._heap) - 1)

    def del_min(self):
        """Remove and return the smallest item."""
        if self.is_empty():
            raise IndexError("priority queue underflow")
        heap = self._heap
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sink(0)
        return top

    # ----- heap helpers ------------------------------------------------------
    def _swim(self, k):
        """Move the item at index ``k`` up until the heap property holds."""
        heap = self._heap
        while k > 0:
            parent = (k - 1) // 2
            if heap[k] < heap[parent]:
                heap[k], heap[parent] = heap[parent], heap[k]
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the item at index ``k`` down until the heap property holds."""
        heap = self._heap
        n = len(heap)
        while True:
            left = 2 * k + 1
            if left >= n:
                break
            smallest = left
            right = left + 1
            if right < n and heap[right] < heap[left]:
                smallest = right
            if heap[smallest] < heap[k]:
                heap[k], heap[smallest] = heap[smallest], heap[k]
                k = smallest
            else:
                break
