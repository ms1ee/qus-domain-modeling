"""Shortest path computation over the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (MinPQ).
Three query modes are supported:

* shortest_distance - minimise the physical distance travelled.
* least_transfer    - minimise the number of line transfers (distance breaks ties).
* comprehensive     - minimise a composite score: distance plus a penalty per transfer.

An optional maximum transfer limit and a soft line preference are supported.
"""

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score penalty for each transfer, expressed in meters of equivalent distance.
TRANSFER_PENALTY_M = 1000.0
# Soft penalty (meters of equivalent distance) for each edge outside the preferred lines.
PREFERENCE_PENALTY_M = 200.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (soft preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown query mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored with a (key, sequence) ordering so that equal keys are
    served in insertion order and items themselves never need to be comparable.
    """

    def __init__(self):
        self._heap = []   # entries: (key, sequence, item)
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self._heap

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        self._heap.append((key, self._seq, item))
        self._seq += 1
        self._swim(len(self._heap) - 1)

    def min(self):
        """Return (key, item) of the smallest entry without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        key, _, item = self._heap[0]
        return key, item

    def del_min(self):
        """Remove and return (key, item) of the smallest entry."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i, j):
        a = self._heap[i]
        b = self._heap[j]
        return (a[0], a[1]) < (b[0], b[1])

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


class ShortestPath:
    """Single-source shortest paths using Dijkstra's algorithm with a MinPQ.

    Attributes:
        graph: The Graph being searched.
        source: Station number of the origin.
        config: PathfindingConfig used for the search.
        dist_to: dict station number -> physical distance (meters) from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source vertex: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._edge_to = {}
        self._transfers = {}
        self._penalty = {}
        self._arrival_line = {}
        self._key = {}
        self._run()

    def _key_for(self, distance, transfers, penalty):
        """Build the comparison key (primary, secondary) according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + penalty + TRANSFER_PENALTY_M * transfers, float(transfers))
        return (distance + penalty, float(transfers))

    def _preference_penalty(self, line):
        """Soft penalty for traversing a line outside the configured preferences."""
        preferred = self.config.preferred_lines
        if not preferred or line in preferred:
            return 0.0
        return PREFERENCE_PENALTY_M

    def _record(self, vertex, distance, transfers, penalty, arrival_line, edge, key):
        """Store the best known state of a vertex."""
        self.dist_to[vertex] = distance
        self._transfers[vertex] = transfers
        self._penalty[vertex] = penalty
        self._arrival_line[vertex] = arrival_line
        self._edge_to[vertex] = edge
        self._key[vertex] = key

    def _run(self):
        """Execute Dijkstra's algorithm from the source vertex."""
        start_key = self._key_for(0.0, 0, 0.0)
        self._record(self.source, 0.0, 0, 0.0, None, None, start_key)
        pq = MinPQ()
        pq.insert(start_key, self.source)
        done = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            key, u = pq.del_min()
            # Lazy deletion: skip stale queue entries.
            if u in done or key != self._key[u]:
                continue
            done.add(u)
            arrival = self._arrival_line[u]
            for edge in self.graph.get_edges(u):
                v = edge.dest
                if v in done:
                    continue
                step = 1 if (arrival is not None and arrival != edge.line) else 0
                new_transfers = self._transfers[u] + step
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_distance = self.dist_to[u] + edge.weight
                new_penalty = self._penalty[u] + self._preference_penalty(edge.line)
                new_key = self._key_for(new_distance, new_transfers, new_penalty)
                if v not in self._key or new_key < self._key[v]:
                    self._record(v, new_distance, new_transfers, new_penalty, edge.line, edge, new_key)
                    pq.insert(new_key, v)

    def has_path(self, target):
        """Return True if the target station is reachable under the configured constraints."""
        return target in self.dist_to

    def path_with_edges(self, target):
        """Reconstruct the path to a target by backtracking from the target.

        Returns:
            (vertices, edges) where vertices = [target, ..., source] (end to start)
            and edges[i] is the edge that enters vertices[i] from vertices[i+1].
            Returns ([], []) if the target is unreachable.
        """
        if target not in self.dist_to:
            return [], []
        vertices = [target]
        edges = []
        v = target
        while v != self.source:
            edge = self._edge_to[v]
            edges.append(edge)
            v = edge.source
            vertices.append(v)
        return vertices, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target (0 if unreachable)."""
        if target not in self._transfers:
            return 0
        return self._transfers[target]
