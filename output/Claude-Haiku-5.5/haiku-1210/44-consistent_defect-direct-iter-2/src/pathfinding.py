"""Shortest path computation with Dijkstra's algorithm over the subway graph.

The search runs over *states* ``(station number, line the train arrived on)``
so that line changes (transfers) can be counted and penalized. The edge weight
(base weight) is the actual distance in meters; each query mode adds extra
cost terms:

* ``shortest_distance``: distance only.
* ``least_transfer``: each transfer costs a very large weight, so the path with
  the fewest transfers wins; distance breaks ties.
* ``comprehensive``: distance plus a transfer penalty (a composite score).

A preferred-line penalty applies to edges outside the preferred lines, and a
maximum transfer limit prunes paths that transfer too often.
"""

from min_pq import MinPQ

TRANSFER_PENALTY_METERS = 2000.0
LEAST_TRANSFER_WEIGHT = 1.0e9
LINE_PREFERENCE_PENALTY_METERS = 1000.0

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)


class NoPathError(Exception):
    """Raised when no route satisfies the constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class RouteResult:
    """The result of a path query.

    Attributes:
        source: Start station number.
        target: End station number.
        stations: Station numbers ordered from start to end.
        edges: Edges used, ordered from start to end.
        distance: Total distance in meters.
        transfers: Number of line changes.
        mode: Query mode used.
    """

    def __init__(self, source, target, stations, edges, distance, transfers, mode):
        self.source = source
        self.target = target
        self.stations = stations
        self.edges = edges
        self.distance = distance
        self.transfers = transfers
        self.mode = mode


class ShortestPath:
    """Dijkstra-based path finder.

    Args:
        graph: The ``Graph`` to search.
        source: Start station number.
        config: Optional ``PathfindingConfig``.

    Attributes:
        dist_to: dict station number -> total distance in meters of the chosen
            route from ``source`` (only for reachable stations).
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._state_cost = {}
        self._state_dist = {}
        self._state_transfers = {}
        self._state_prev = {}
        self._best_state = {}
        self._compute()

    def _step_cost(self, edge, is_transfer):
        """Cost of traversing ``edge`` under the configured mode."""
        config = self.config
        cost = float(edge.distance)
        if is_transfer:
            if config.mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT
            elif config.mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_METERS
        if config.preferred_lines and edge.line not in config.preferred_lines:
            cost += LINE_PREFERENCE_PENALTY_METERS
        return cost

    def _compute(self):
        """Run Dijkstra's algorithm over (station, arrival line) states."""
        start = (self.source, None)
        self._state_cost[start] = 0.0
        self._state_dist[start] = 0
        self._state_transfers[start] = 0
        self._state_prev[start] = None

        pq = MinPQ()
        pq.insert(start, 0.0)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            current_cost = self._state_cost[state]

            for edge in self.graph.adjacent(node):
                is_transfer = line is not None and edge.line != line
                transfers = self._state_transfers[state] + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue
                cost = current_cost + self._step_cost(edge, is_transfer)
                if next_state not in self._state_cost or cost < self._state_cost[next_state]:
                    self._state_cost[next_state] = cost
                    self._state_dist[next_state] = self._state_dist[state] + edge.distance
                    self._state_transfers[next_state] = transfers
                    self._state_prev[next_state] = (state, edge)
                    pq.insert(next_state, cost)

        # Pick the cheapest state for every reachable station.
        for state in settled:
            node = state[0]
            cost = self._state_cost[state]
            best = self._best_state.get(node)
            if best is None or cost < self._state_cost[best]:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the constraints."""
        return target in self._best_state

    def _state_for(self, target):
        state = self._best_state.get(target)
        if state is None:
            raise NoPathError(f"station {target} is not reachable from station {self.source}")
        return state

    def path_with_edges(self, target):
        """Return the path to ``target`` as ``(stations, edges)``.

        Both lists are ordered from the source to the target. ``stations``
        contains station numbers; ``edges`` contains the ``Edge`` objects used.

        Raises:
            NoPathError: If the target is unreachable.
        """
        state = self._state_for(target)
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            prev = self._state_prev[state]
            if prev is None:
                break
            prev_state, edge = prev
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the chosen path to ``target``."""
        return self._state_transfers[self._state_for(target)]

    def get_distance(self, target):
        """Return the total distance in meters to ``target``."""
        self._state_for(target)
        return self.dist_to[target]

    def route_to(self, target):
        """Return a ``RouteResult`` describing the path to ``target``."""
        stations, edges = self.path_with_edges(target)
        return RouteResult(
            source=self.source,
            target=target,
            stations=stations,
            edges=edges,
            distance=self.get_distance(target),
            transfers=self.get_transfer_count(target),
            mode=self.config.mode,
        )


def _query(graph, source, target, mode, max_transfers, preferred_lines):
    config = PathfindingConfig(mode, max_transfers, preferred_lines)
    return ShortestPath(graph, source, config).route_to(target)


def find_shortest_distance_path(graph, source, target, max_transfers=None, preferred_lines=None):
    """Shortest-distance path query."""
    return _query(graph, source, target, MODE_SHORTEST_DISTANCE, max_transfers, preferred_lines)


def find_least_transfer_path(graph, source, target, max_transfers=None, preferred_lines=None):
    """Minimum-transfer path query."""
    return _query(graph, source, target, MODE_LEAST_TRANSFER, max_transfers, preferred_lines)


def find_comprehensive_path(graph, source, target, max_transfers=None, preferred_lines=None):
    """Comprehensive optimal path query (distance plus transfer penalty)."""
    return _query(graph, source, target, MODE_COMPREHENSIVE, max_transfers, preferred_lines)
