"""Shortest path computation over the subway network using Dijkstra's algorithm.

Search states are tuples ``(station, line, transfers)`` so that the number of
transfers made so far and the line currently being ridden are known at every
step. This makes minimum-transfer routing and transfer limits exact.

Supported modes:
    shortest_distance: minimise total distance (meters).
    least_transfer:    minimise transfers first, then distance.
    comprehensive:     minimise a composite score of estimated travel time
                       (1.5 min/km plus 5 min per transfer).
"""

try:
    from .minpq import MinPQ
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from minpq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Lexicographic weight that makes one transfer worth more than any distance.
TRANSFER_WEIGHT_M = 1_000_000_000.0
# Soft penalty for riding a line that is not in the preferred list.
PREFERRED_LINE_PENALTY_M = 1000.0
PREFERRED_LINE_PENALTY_MIN = 1.5
# Constants of the comprehensive score.
SPEED_MIN_PER_KM = 1.5
TRANSFER_TIME_MIN = 5.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Single-source shortest path result computed with Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping of station number to the physical distance (meters)
            of the best path found from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._state_cost = {}   # state -> accumulated mode cost
        self._state_dist = {}   # state -> accumulated distance (meters)
        self._edge_to = {}      # state -> (previous state, Edge)
        self._settled = set()   # finalised states
        self._best_state = {}   # station number -> best settled state
        self._run()

    # ----- cost model ----------------------------------------------------

    def _step_cost(self, edge, transfer):
        """Return the mode-dependent cost of traversing ``edge``."""
        preferred = self.config.preferred_lines
        off_preference = bool(preferred) and edge.line not in preferred
        mode = self.config.mode

        if mode == MODE_SHORTEST_DISTANCE:
            penalty = PREFERRED_LINE_PENALTY_M if off_preference else 0.0
            return edge.distance + penalty

        if mode == MODE_LEAST_TRANSFER:
            penalty = PREFERRED_LINE_PENALTY_M if off_preference else 0.0
            return transfer * TRANSFER_WEIGHT_M + edge.distance + penalty

        # comprehensive: composite score in minutes
        penalty = PREFERRED_LINE_PENALTY_MIN if off_preference else 0.0
        return (edge.distance / 1000.0) * SPEED_MIN_PER_KM + transfer * TRANSFER_TIME_MIN + penalty

    # ----- Dijkstra ------------------------------------------------------

    def _run(self):
        """Run Dijkstra's algorithm and populate the result tables."""
        start = (self.source, None, 0)
        self._state_cost[start] = 0.0
        self._state_dist[start] = 0
        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in self._settled:
                continue
            self._settled.add(state)
            station, cur_line, transfers = state

            for edge in self.graph.adj(station):
                transfer = 1 if (cur_line is not None and edge.line != cur_line) else 0
                new_transfers = transfers + transfer
                max_t = self.config.max_transfers
                if max_t is not None and new_transfers > max_t:
                    continue

                new_state = (edge.dest, edge.line, new_transfers)
                if new_state in self._settled:
                    continue
                new_cost = cost + self._step_cost(edge, transfer)
                old_cost = self._state_cost.get(new_state)
                if old_cost is None or new_cost < old_cost:
                    self._state_cost[new_state] = new_cost
                    self._state_dist[new_state] = self._state_dist[state] + edge.distance
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick the best settled state for every station.
        for state in self._settled:
            station = state[0]
            current = self._best_state.get(station)
            if current is None or self._state_cost[state] < self._state_cost[current]:
                self._best_state[station] = state
        for station, state in self._best_state.items():
            self.dist_to[station] = self._state_dist[state]

    # ----- queries -------------------------------------------------------

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path from the source to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of station
            numbers from source to target and ``edges`` the list of traversed
            Edge objects. Both are empty if the target is unreachable.
        """
        if target == self.source:
            return [self.source], []
        if target not in self._best_state:
            return [], []

        state = self._best_state[target]
        stations = [target]
        edges = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the best path to ``target``."""
        if target not in self._best_state:
            return 0
        return self._best_state[target][2]
