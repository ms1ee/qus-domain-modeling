"""
Shortest-path computation for the subway network.

The search runs Dijkstra's algorithm over *states* of the form
``(station, current_line, transfers_so_far)``. This lets the search honour
the maximum transfer limit, line preferences and the transfer penalties of
each optimisation mode while still reporting per-station results.
"""

from minpq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cap on transfers used when no maximum is configured (keeps the state space finite).
DEFAULT_TRANSFER_CAP = 10
# Penalty (in meters-equivalent cost units) added for every transfer.
COMPREHENSIVE_TRANSFER_PENALTY = 1000.0
LEAST_TRANSFER_PENALTY = 1e9
# Tiny tie-breaker: among equal-distance routes in shortest_distance mode,
# prefer the one with fewer transfers. It does not affect reported distances.
SHORTEST_DISTANCE_TIE_BREAK_PENALTY = 1e-6
# Penalty for travelling on a line that is not in the preferred list.
LINE_PREFERENCE_PENALTY = 500.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of ``VALID_MODES``.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{self.mode}', choose from {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")

    def transfer_penalty(self):
        """Cost added per transfer according to the optimisation mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_PENALTY
        if self.mode == MODE_COMPREHENSIVE:
            return COMPREHENSIVE_TRANSFER_PENALTY
        return SHORTEST_DISTANCE_TIE_BREAK_PENALTY

    def transfer_cap(self):
        """Maximum transfers the search may use."""
        if self.max_transfers is None:
            return DEFAULT_TRANSFER_CAP
        return self.max_transfers


class ShortestPath:
    """Dijkstra-based shortest path from a source station.

    Attributes:
        dist_to: dict mapping station number -> physical shortest distance
            (meters) from the source, under the configured constraints.
    """

    def __init__(self, graph, source, config=None):
        if graph is None or not hasattr(graph, "adj"):
            raise TypeError("graph must provide an adjacency structure ('adj')")
        if source not in graph.adj:
            raise ValueError(f"unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._cost_to = {}
        self._best_state = {}
        self._parent = {}
        self._run()

    def _neighbors(self, vertex):
        if hasattr(self.graph, "neighbors"):
            return self.graph.neighbors(vertex)
        return self.graph.adj.get(vertex, [])

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line, transfers) states."""
        cfg = self.config
        cap = cfg.transfer_cap()
        transfer_penalty = cfg.transfer_penalty()
        preferred = set(cfg.preferred_lines)

        start = (self.source, None, 0)
        best_cost = {start: 0.0}
        best_dist = {start: 0.0}
        settled = set()

        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            vertex, line, transfers = state
            dist = best_dist[state]

            # The first settled state of a station has the minimal cost for it.
            if vertex not in self._best_state:
                self._best_state[vertex] = state
                self._cost_to[vertex] = cost
            # Track the physical shortest distance to each station.
            if vertex not in self.dist_to or dist < self.dist_to[vertex]:
                self.dist_to[vertex] = dist

            for edge in self._neighbors(vertex):
                next_transfers = transfers
                extra_cost = 0.0
                if line is not None and edge.line != line:
                    next_transfers = transfers + 1
                    if next_transfers > cap:
                        continue
                    extra_cost += transfer_penalty
                if preferred and edge.line not in preferred:
                    extra_cost += LINE_PREFERENCE_PENALTY

                next_state = (edge.dest, edge.line, next_transfers)
                if next_state in settled:
                    continue
                next_cost = cost + edge.weight + extra_cost
                if next_cost < best_cost.get(next_state, float("inf")):
                    best_cost[next_state] = next_cost
                    best_dist[next_state] = dist + edge.weight
                    self._parent[next_state] = (state, edge)
                    pq.insert(next_cost, next_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station numbers and edges of the path to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the ordered list
            of station numbers from source to target and ``edges`` the ordered
            list of ``Edge`` objects travelled. Returns ``([], [])`` if the
            target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [state[0]]
        edges = []
        while state in self._parent:
            previous, edge = self._parent[state]
            edges.append(edge)
            stations.append(previous[0])
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``.

        Returns 0 if the target is unreachable; use ``has_path_to`` to check.
        """
        if target not in self._best_state:
            return 0
        return self._best_state[target][2]

    def get_cost(self, target):
        """Return the internal optimisation cost of the path to ``target``."""
        return self._cost_to.get(target, float("inf"))
