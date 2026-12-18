"""Shortest-path computation on the subway graph using Dijkstra's algorithm.

The search runs over states (station number, current line). Changing lines at
a station counts as one transfer. This lets the algorithm honour transfer
limits and line-based optimization modes:

    shortest_distance : minimise total distance (ties: fewer transfers)
    least_transfer    : minimise transfers (ties: shorter distance)
    comprehensive     : distance plus a penalty per transfer

Line preferences act as a final tie-breaker: distance travelled on lines that
are not preferred is minimised among otherwise equal routes.

Priority queue: a binary heap (MinPQ), giving O((V+E) log V) complexity.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance penalty (meters) for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")


class MinPQ:
    """Min priority queue implemented on a binary heap.

    Items with equal priority are served in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        source: Source station number.
        config: PathfindingConfig in use.
        dist_to: dict mapping reachable station number -> travelled distance (m)
            of the optimal route found for that station.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to = {}

        self._state_cost = {}
        self._state_dist = {}
        self._state_transfers = {}
        self._state_nonpref = {}
        self._state_prev = {}
        self._best_state = {}

        self._search()

    # ----- cost model -----------------------------------------------------
    def _cost(self, dist, transfers, nonpref):
        """Build the lexicographic cost tuple for a partial route."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, dist, nonpref)
        if mode == MODE_COMPREHENSIVE:
            return (dist + TRANSFER_PENALTY_M * transfers, transfers, nonpref)
        return (dist, transfers, nonpref)

    # ----- Dijkstra search -----------------------------------------------
    def _search(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start = (self.source, None)
        self._state_cost[start] = self._cost(0, 0, 0)
        self._state_dist[start] = 0
        self._state_transfers[start] = 0
        self._state_nonpref[start] = 0

        pq = MinPQ()
        pq.insert(self._state_cost[start], start)
        settled = set()
        settled_order = []

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            settled_order.append(state)

            node, line = state
            dist = self._state_dist[state]
            transfers = self._state_transfers[state]
            nonpref = self._state_nonpref[state]

            for edge in self.graph.neighbors(node):
                new_line = edge.line
                new_transfers = transfers
                if line is not None and new_line != line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_state = (edge.dest, new_line)
                if new_state in settled:
                    continue

                new_dist = dist + edge.distance
                new_nonpref = nonpref
                if preferred and new_line not in preferred:
                    new_nonpref += edge.distance

                new_cost = self._cost(new_dist, new_transfers, new_nonpref)
                old_cost = self._state_cost.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    self._state_cost[new_state] = new_cost
                    self._state_dist[new_state] = new_dist
                    self._state_transfers[new_state] = new_transfers
                    self._state_nonpref[new_state] = new_nonpref
                    self._state_prev[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the best settled state for every reachable station.
        for state in settled_order:
            node = state[0]
            if node not in self._best_state or \
                    self._state_cost[state] < self._state_cost[self._best_state[node]]:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]

    # ----- results --------------------------------------------------------
    def has_path(self, target):
        """Return True if the target station is reachable under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the optimal route to target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed in order).
            If the target is unreachable, returns ([], []).
        """
        if target not in self._best_state:
            return [], []
        if target == self.source:
            return [self.source], []

        state = self._best_state[target]
        edges = []
        while state in self._state_prev:
            prev_state, edge = self._state_prev[state]
            edges.append(edge)
            state = prev_state
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal route to target.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target == self.source:
            return 0
        if target not in self._best_state:
            raise ValueError("target station is unreachable under the current configuration")
        return self._state_transfers[self._best_state[target]]
