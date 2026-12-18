"""Binary min-heap priority queue used by Dijkstra's algorithm.

Operations insert and del_min run in O(log N), which together with the
edge relaxations gives the O((V+E) log V) bound for Dijkstra's algorithm.
"""


class MinPQ:
    """A minimum priority queue implemented as an array-based binary heap.

    Items must support the '<' operator. Tuples such as (cost, seq, payload)
    are commonly used so that the payload itself is never compared.
    """

    def __init__(self):
        self._heap = []

    def insert(self, item):
        """Add an item to the queue in O(log N)."""
        self._heap.append(item)
        self._swim(len(self._heap) - 1)

    def min(self):
        """Return the smallest item without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self._heap[0]

    def del_min(self):
        """Remove and return the smallest item in O(log N)."""
        if self.is_empty():
            raise IndexError("priority queue underflow")
        heap = self._heap
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sink(0)
        return top

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items currently in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def _swim(self, k):
        """Move the item at index k up until the heap order is restored."""
        heap = self._heap
        while k > 0:
            parent = (k - 1) // 2
            if heap[k] < heap[parent]:
                heap[k], heap[parent] = heap[parent], heap[k]
                k = parent
            else:
                break

    def _sink(self, k):
        """Move the item at index k down until the heap order is restored."""
        heap = self._heap
        n = len(heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and heap[child + 1] < heap[child]:
                child += 1
            if heap[child] < heap[k]:
                heap[k], heap[child] = heap[child], heap[k]
                k = child
            else:
                break
