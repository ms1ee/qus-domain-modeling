"""Path calculation: priority queue, path configuration and Dijkstra's algorithm.

The search runs over states (station, arrival line). Keeping the arrival line
in the state lets the algorithm count line changes (transfers) exactly, which
is required for the transfer limit and the least-transfer / comprehensive modes.
"""

import heapq
import itertools


MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0

# Cost multiplier for edges not on the preferred lines (only if preferences are set).
NON_PREFERRED_LINE_FACTOR = 1.5


class PathfindingConfig:
    """Query configuration for path calculation.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum number of line changes allowed, or None for no limit.
        preferred_lines: list of line names preferred by the passenger.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'; choose from {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def __repr__(self):
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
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
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based path finder over a Graph.

    After construction the search is complete; use ``dist_to``,
    ``has_path_to``, ``path_with_edges`` and ``get_transfer_count`` to query it.

    Attributes:
        dist_to: dict mapping station number -> real travelled distance (meters)
            of the best state reaching that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {source: 0.0}
        self._states = {}   # state -> (real distance, transfers, weighted distance)
        self._costs = {}    # state -> comparable cost tuple
        self._pred = {}     # state -> (previous state, edge used to reach it)
        self._best = {}     # station number -> best state reaching it
        self._run()

    def _cost(self, weighted, transfers):
        """Build the comparable cost of a state according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted)
        if mode == MODE_COMPREHENSIVE:
            return (weighted + TRANSFER_PENALTY_M * transfers,)
        return (weighted,)

    def _run(self):
        """Run Dijkstra's algorithm over (station, arrival line) states."""
        start = (self.source, None)
        self._states[start] = (0.0, 0, 0.0)
        self._costs[start] = self._cost(0.0, 0)
        self._best[self.source] = start

        pq = MinPQ()
        pq.insert(self._costs[start], start)
        settled = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            vertex, prev_line = state
            real, transfers, weighted = self._states[state]

            for edge in self.graph.adjacent(vertex):
                is_transfer = prev_line is not None and edge.line != prev_line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue

                factor = 1.0
                if preferred and edge.line not in preferred:
                    factor = NON_PREFERRED_LINE_FACTOR
                new_real = real + edge.distance
                new_weighted = weighted + edge.distance * factor
                new_cost = self._cost(new_weighted, new_transfers)

                old_cost = self._costs.get(new_state)
                if old_cost is not None and new_cost >= old_cost:
                    continue

                self._states[new_state] = (new_real, new_transfers, new_weighted)
                self._costs[new_state] = new_cost
                self._pred[new_state] = (state, edge)
                pq.insert(new_cost, new_state)

                best = self._best.get(edge.dest)
                if best is None or best == new_state or new_cost < self._costs[best]:
                    self._best[edge.dest] = new_state
                    self.dist_to[edge.dest] = new_real

    def has_path_to(self, target):
        """Return True if target is reachable under the query constraints."""
        return target in self._best

    def path_with_edges(self, target):
        """Return the path from the source to target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed in order).
            ([], []) if target is unreachable.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        edges = []
        while state in self._pred:
            prev_state, edge = self._pred[state]
            edges.append(edge)
            state = prev_state
        edges.reverse()
        vertices = [self.source] + [edge.dest for edge in edges]
        return vertices, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to target.

        Returns:
            int: transfer count, or -1 if target is unreachable.
        """
        if target not in self._best:
            return -1
        return self._states[self._best[target]][1]
