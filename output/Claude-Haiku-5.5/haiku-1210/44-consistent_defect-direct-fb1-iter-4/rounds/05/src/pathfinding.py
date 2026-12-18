"""Path calculation: Dijkstra's shortest path with transfer-aware states.

The search runs over states (station number, line used to arrive, transfers so
far). This allows the algorithm to count line changes (transfers), enforce a
maximum transfer limit, apply line preferences and handle multi-line interchange
stations correctly.

Supported modes:
    shortest_distance: minimise total distance in meters (default).
    least_transfer:    minimise number of transfers, then distance.
    comprehensive:     minimise distance plus an equivalent penalty per transfer
                       (about 5 minutes, i.e. ~3333 m at 1.5 min/km).

Attributes such as ``dist_to`` always report the physical distance in meters of
the selected path, independent of the internal search cost used by the mode.

This module depends only on the standard library so that it can be imported
regardless of how the package is laid out on sys.path.
"""

import heapq
import itertools
import math

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Large weight making one transfer more costly than any realistic distance.
TRANSFER_WEIGHT = 1e9
# Distance-equivalent cost of one transfer used by the comprehensive mode.
TRANSFER_EQUIVALENT_METERS = 3333.0
# Soft penalty for travelling on a line that is not in the preference list.
PREFERENCE_PENALTY_METERS = 500.0


class _MinPQ:
    """Binary-heap minimum priority queue used by Dijkstra's algorithm."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with a priority key. O(log n)."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key. O(log n)."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def is_empty(self):
        """Return True if the queue is empty."""
        return not self._heap


class PathCalculationError(Exception):
    """Raised when a path cannot be computed."""


class NoPathError(PathCalculationError):
    """Raised when no path exists under the current constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODES (default: shortest_distance).
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) \
                    or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(x) for x in (preferred_lines or [])]


class ShortestPath:
    """Single-source shortest path computation (Dijkstra's algorithm).

    Attributes:
        source: source station number.
        config: the PathfindingConfig in use.
        dist_to: dict mapping every station number of the graph to the physical
            distance in meters of the optimal path from the source. Unreachable
            stations map to math.inf.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise PathCalculationError(f"Station number {source} is not in the network")
        self._graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._state_cost = {}
        self._state_dist = {}
        self._state_prev = {}
        self._best_state = {}
        self._run()

    # ------------------------------------------------------------------
    # Core algorithm
    # ------------------------------------------------------------------
    def _edge_cost(self, edge, is_transfer):
        """Compute the search cost of traversing an edge in the current mode."""
        distance = float(edge.weight)
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            cost = distance
        elif mode == MODE_LEAST_TRANSFER:
            cost = is_transfer * TRANSFER_WEIGHT + distance
        else:  # comprehensive
            cost = distance + is_transfer * TRANSFER_EQUIVALENT_METERS
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += PREFERENCE_PENALTY_METERS
        return cost

    def _run(self):
        """Run Dijkstra's algorithm over (station, line, transfers) states."""
        graph = self._graph
        max_transfers = self.config.max_transfers

        start = (self.source, None, 0)
        self._state_cost[start] = 0.0
        self._state_dist[start] = 0.0
        self._state_prev[start] = None

        pq = _MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue  # stale queue entry (lazy deletion)
            settled.add(state)

            node, line, transfers = state
            base_dist = self._state_dist[state]
            for edge in graph.adjacent(node):
                is_transfer = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + is_transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_state = (edge.dest, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_cost = cost + self._edge_cost(edge, is_transfer)
                if new_cost < self._state_cost.get(new_state, math.inf):
                    self._state_cost[new_state] = new_cost
                    self._state_dist[new_state] = base_dist + float(edge.distance)
                    self._state_prev[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the best state for every station (lowest search cost).
        self._best_state[self.source] = start
        for state, cost in self._state_cost.items():
            node = state[0]
            if node == self.source:
                continue
            if node not in self._best_state or cost < self._state_cost[self._best_state[node]]:
                self._best_state[node] = state

        self.dist_to = {vertex: math.inf for vertex in graph.vertices()}
        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]
        self.dist_to[self.source] = 0.0

    # ------------------------------------------------------------------
    # Query API
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edges of the optimal path to target.

        Returns:
            (list[int], list[Edge]): station numbers from source to target, and the
            edges between consecutive stations (len(edges) == len(stations) - 1).

        Raises:
            NoPathError: if the target is unreachable.
        """
        if not self.has_path_to(target):
            raise NoPathError(f"No path exists to station number {target}")
        state = self._best_state[target]
        nodes = [target]
        edges = []
        while self._state_prev.get(state) is not None:
            prev_state, edge = self._state_prev[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to target.

        Raises:
            NoPathError: if the target is unreachable.
        """
        if not self.has_path_to(target):
            raise NoPathError(f"No path exists to station number {target}")
        return self._best_state[target][2]

    def get_total_distance(self, target):
        """Return the total physical distance (meters) of the optimal path to target."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)
