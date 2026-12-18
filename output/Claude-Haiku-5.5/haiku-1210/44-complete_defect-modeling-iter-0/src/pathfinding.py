"""Shortest-path computation on the subway graph using Dijkstra's algorithm.

The search runs over states ``(station, line_of_arrival)`` so that line
changes (transfers) can be counted and penalised. Cost of a path is:

    sum(edge distances)
    + transfer_penalty(mode) * number_of_transfers
    + LINE_PREFERENCE_PENALTY for each segment not on a preferred line

Modes:
    shortest_distance: transfers carry no penalty; minimises distance.
    least_transfer:    transfers dominate the cost; distance breaks ties.
    comprehensive:     each transfer adds a moderate penalty.

Distances reported by ``dist_to`` are always the real travelled distances.
"""

from models import Graph  # noqa: F401  (documented dependency for type clarity)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

TRANSFER_PENALTY_BY_MODE = {
    MODE_SHORTEST_DISTANCE: 0.0,
    MODE_LEAST_TRANSFER: 1e9,
    MODE_COMPREHENSIVE: 1000.0,
}

LINE_PREFERENCE_PENALTY = 300.0


class PathfindingConfig:
    """Options controlling path search.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Line names favoured during the search.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored with their priority and an insertion sequence number so
    that equal priorities are served in FIFO order and items are never compared.
    """

    def __init__(self):
        self._heap = []
        self._seq = 0

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, priority, item):
        """Insert an item with the given priority in O(log n)."""
        self._heap.append((priority, self._seq, item))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min(self):
        """Return ``(priority, item)`` of the smallest entry without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = self._heap[0]
        return priority, item

    def del_min(self):
        """Remove and return ``(priority, item)`` of the smallest entry."""
        heap = self._heap
        if not heap:
            raise IndexError("priority queue is empty")
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _less(self, i, j):
        a, b = self._heap[i], self._heap[j]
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


class _StateInfo:
    """Best-known information for one search state."""

    __slots__ = ("cost", "distance", "transfers", "pred", "edge")

    def __init__(self, cost, distance, transfers, pred, edge):
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.pred = pred
        self.edge = edge


class ShortestPath:
    """Single-source shortest paths computed with Dijkstra's algorithm.

    Args:
        graph: The ``Graph`` to search.
        source: Station number of the origin.
        config: Optional ``PathfindingConfig``; defaults are used if omitted.

    Attributes:
        dist_to: dict mapping reachable station number to travelled distance (m).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._validate_config(self.config)

        self.dist_to = {}
        self.transfers_to = {}
        self._best_state = {}
        self._info = {}
        self._run()

    @staticmethod
    def _validate_config(config):
        if config.mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{config.mode}'")
        if config.max_transfers is not None:
            if isinstance(config.max_transfers, bool) or not isinstance(config.max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if config.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        config = self.config
        transfer_penalty = TRANSFER_PENALTY_BY_MODE[config.mode]
        preferred = set(config.preferred_lines)
        max_transfers = config.max_transfers
        info = self._info

        start = (self.source, None)
        info[start] = _StateInfo(0.0, 0.0, 0, None, None)
        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            current = info[state]

            for edge in self.graph.adjacent(node):
                nxt = edge.other_end(node)
                if nxt == node:
                    continue
                transfer = 1 if (line is not None and edge.line != line) else 0
                new_transfers = current.transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                penalty = LINE_PREFERENCE_PENALTY if (preferred and edge.line not in preferred) else 0.0
                new_cost = current.cost + edge.weight + transfer * transfer_penalty + penalty
                nstate = (nxt, edge.line)
                if nstate in settled:
                    continue
                existing = info.get(nstate)
                if existing is None or new_cost < existing.cost:
                    info[nstate] = _StateInfo(
                        new_cost, current.distance + edge.weight, new_transfers, state, edge
                    )
                    pq.insert(new_cost, nstate)

        # Pick the cheapest settled state for every reachable station.
        best = {}
        for state in settled:
            node = state[0]
            if node not in best or info[state].cost < info[best[node]].cost:
                best[node] = state
        self._best_state = best
        for node, state in best.items():
            self.dist_to[node] = info[state].distance
            self.transfers_to[node] = info[state].transfers

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Args:
            target: Station number of the destination.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the ordered list of
            station numbers from source to target and ``edges`` the list of
            ``Edge`` objects between consecutive stations. Both are empty if the
            target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [state[0]]
        edges = []
        while self._info[state].pred is not None:
            edges.append(self._info[state].edge)
            state = self._info[state].pred
            stations.append(state[0])
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Returns 0 if the target is unreachable; call ``has_path_to`` first.
        """
        return self.transfers_to.get(target, 0)
