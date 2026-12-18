"""Binary min-heap priority queue used by Dijkstra's algorithm."""


class MinPQ:
    """Min priority queue implemented as a binary heap.

    Each entry is a (key, item) pair. Keys must be mutually comparable; tuples
    of numbers are supported. A monotonically increasing counter is stored with
    each entry so that items themselves never need to be comparable and ties
    are broken by insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = 0

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._heap.append((key, self._counter, item))
        self._counter += 1
        self._sift_up(len(self._heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        self._check_not_empty()
        return self._heap[0][0]

    def min(self):
        """Return the item with the smallest key without removing it."""
        self._check_not_empty()
        return self._heap[0][2]

    def del_min(self):
        """Remove and return a (key, item) pair with the smallest key."""
        self._check_not_empty()
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def is_empty(self):
        """Return True if the queue holds no entries."""
        return not self._heap

    def size(self):
        """Return the number of entries in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def _check_not_empty(self):
        if not self._heap:
            raise IndexError("MinPQ is empty")

    def _sift_up(self, index):
        heap = self._heap
        entry = heap[index]
        while index > 0:
            parent = (index - 1) // 2
            if entry[:2] < heap[parent][:2]:
                heap[index] = heap[parent]
                index = parent
            else:
                break
        heap[index] = entry

    def _sift_down(self, index):
        heap = self._heap
        size = len(heap)
        entry = heap[index]
        while True:
            left = 2 * index + 1
            if left >= size:
                break
            right = left + 1
            child = right if right < size and heap[right][:2] < heap[left][:2] else left
            if heap[child][:2] < entry[:2]:
                heap[index] = heap[child]
                index = child
            else:
                break
        heap[index] = entry
