"""Shortest path computation over the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue
(``MinPQ``), giving O((V+E) log V) time. The search state is
``(station number, line of the last edge)`` so that line changes (transfers)
can be counted, limited and penalised.
"""

import heapq
import itertools

from models import Edge  # noqa: F401  (used for type documentation)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters-equivalent) added for every transfer, per mode.
TRANSFER_PENALTY_BY_MODE = {
    MODE_SHORTEST_DISTANCE: 0.0,
    MODE_LEAST_TRANSFER: 1_000_000_000.0,  # transfers dominate distance
    MODE_COMPREHENSIVE: 1000.0,            # a transfer is worth ~1 km of riding
}

# Extra cost for riding a line that is not in the preference list.
NON_PREFERRED_LINE_PENALTY = 300.0


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are served in insertion order; a monotonically
    increasing counter guarantees items themselves are never compared.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    MODES = VALID_MODES

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown query mode '{mode}'")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    @property
    def transfer_penalty(self):
        """Cost added per transfer, determined by the query mode."""
        return TRANSFER_PENALTY_BY_MODE[self.mode]


class ShortestPath:
    """Dijkstra-based shortest path computation from one source station.

    Attributes:
        dist_to: dict station number -> real travelled distance (meters) of the
            selected path to that station.
        transfers_to: dict station number -> number of transfers on that path.
    """

    def __init__(self, graph, source, config=None):
        """Run Dijkstra's algorithm from ``source``.

        Args:
            graph: A ``models.Graph`` instance.
            source: Station number of the starting station.
            config: Optional ``PathfindingConfig``; defaults to shortest distance.

        Raises:
            ValueError: If ``source`` is not a vertex of ``graph``.
        """
        if source not in graph.adj:
            raise ValueError(f"source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self.cost_to = {}
        self.transfers_to = {}
        self._best = {}        # state -> (cost, distance, transfers)
        self._parent = {}      # state -> (previous state, edge) or None
        self._end_state = {}   # station number -> best state reaching it
        self._run()

    def _run(self):
        """Core Dijkstra loop over (station, line) states."""
        start = (self.source, None)
        self._best[start] = (0.0, 0.0, 0)
        self._parent[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        transfer_penalty = self.config.transfer_penalty
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line = state
            cur_cost, cur_dist, cur_transfers = self._best[state]

            for edge in self.graph.adjacent(node):
                new_transfers = cur_transfers
                extra = 0.0
                if line is not None and edge.line != line:
                    new_transfers += 1
                    if max_transfers is not None and new_transfers > max_transfers:
                        continue
                    extra += transfer_penalty
                if preferred and edge.line not in preferred:
                    extra += NON_PREFERRED_LINE_PENALTY

                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue

                new_cost = cur_cost + edge.weight + extra
                new_dist = cur_dist + edge.weight
                candidate = (new_cost, new_dist, new_transfers)
                old = self._best.get(next_state)
                if old is None or candidate < old:
                    self._best[next_state] = candidate
                    self._parent[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

        # Pick the best state for every station (over all lines serving it).
        for state, value in self._best.items():
            node = state[0]
            current = self._end_state.get(node)
            if current is None or value < self._best[current]:
                self._end_state[node] = state

        for node, state in self._end_state.items():
            cost, dist, transfers = self._best[state]
            self.cost_to[node] = cost
            self.dist_to[node] = dist
            self.transfers_to[node] = transfers

    def has_path(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._end_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of
            station numbers from source to target (inclusive) and ``edges`` is
            the list of ``Edge`` objects traversed. If the target is
            unreachable, returns ``([], [])``.
        """
        state = self._end_state.get(target)
        if state is None:
            return [], []

        edges = []
        current = state
        while self._parent[current] is not None:
            previous, edge = self._parent[current]
            edges.append(edge)
            current = previous
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``.

        Returns 0 if the target is unreachable (check ``has_path`` first).
        """
        return self.transfers_to.get(target, 0)
