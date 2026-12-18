"""
Binary min-heap priority queue used by Dijkstra's algorithm.

Each item is stored with a priority. Priorities may be any mutually
comparable values, including tuples, which allows lexicographic cost
comparison. Ties are broken by insertion order so items themselves never
need to be comparable.

Operations run in O(log n) time, which yields the O((V+E) log V) bound for
Dijkstra's algorithm when used with a lazy-insertion strategy.
"""


class MinPQ:
    """A binary min-heap keyed by priority."""

    def __init__(self):
        # Each heap entry is (priority, insertion_counter, item).
        self._heap = []
        self._counter = 0

    def __len__(self):
        return len(self._heap)

    def size(self):
        """Return the number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue contains no items."""
        return not self._heap

    def insert(self, item, priority):
        """Insert an item with the given priority."""
        self._heap.append((priority, self._counter, item))
        self._counter += 1
        self._swim(len(self._heap) - 1)

    def min_priority(self):
        """Return the smallest priority without removing its item."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        heap = self._heap
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sink(0)
        return top[2]

    def _less(self, i, j):
        """Compare entries i and j by (priority, insertion order)."""
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _swim(self, k):
        """Move the entry at index k up until the heap property holds."""
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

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
