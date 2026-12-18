"""Shortest path computation on the subway network.

Dijkstra's algorithm is run over *states* ``(station number, arrival line)``.
This allows counting transfers exactly: changing from one line to another at a
station costs one transfer. Three query modes are supported:

* ``shortest_distance``  - minimise the total distance in meters.
* ``least_transfer``     - minimise the number of transfers, then the distance.
* ``comprehensive``      - composite score: distance + TRANSFER_PENALTY_M per transfer.

Optional constraints:

* ``max_transfers``      - states requiring more transfers are pruned.
* ``preferred_lines``    - edges on non-preferred lines receive a very large cost
                           penalty, so preferred lines are used whenever a route
                           on them exists; other lines are used only as fallback.
"""

try:
    # Used when this module is imported as part of a package (e.g. ``src.pathfinding``).
    from .min_pq import MinPQ
except ImportError:
    # Used when the modules under src/ are imported as top-level modules.
    from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score equivalent of one transfer, in meters (about 5 minutes of travel).
TRANSFER_PENALTY_M = 3000.0
# Cost penalty for using a line that is not in the passenger's preferred lines.
# Large enough to dominate any realistic route length, so that preferred lines win.
PREFERENCE_PENALTY_M = 1e9
# Lexicographic weight used by least_transfer mode (transfers dominate distance).
_TRANSFER_LEX_WEIGHT = 1e12


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers (None = unlimited).
        preferred_lines: list of preferred line names (empty = no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based single-source shortest path search.

    Attributes:
        dist_to: dict station number -> travelled distance in meters along the
            chosen path to that station (only reachable stations are present).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}

        self._cost = {}        # state -> accumulated comparison cost
        self._dist = {}        # state -> accumulated distance in meters
        self._transfers = {}   # state -> accumulated transfer count
        self._prev = {}        # state -> (previous state, Edge used)
        self._best = {}        # station number -> best state reaching it
        self._run()

    # ----- algorithm ---------------------------------------------------------
    def _increment(self, edge, switched):
        """Cost increment of traversing ``edge`` according to the query mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return float(edge.weight)
        if mode == MODE_LEAST_TRANSFER:
            return (_TRANSFER_LEX_WEIGHT if switched else 0.0) + edge.weight
        # comprehensive
        return edge.weight + (TRANSFER_PENALTY_M if switched else 0.0)

    def _run(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        max_tr = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = (self.source, None)
        self._cost[start] = 0.0
        self._dist[start] = 0.0
        self._transfers[start] = 0

        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > self._cost[state]:
                continue  # stale queue entry
            node, line = state
            for edge in self.graph.adj(node):
                switched = line is not None and edge.line != line
                transfers = self._transfers[state] + (1 if switched else 0)
                if max_tr is not None and transfers > max_tr:
                    continue
                inc = self._increment(edge, switched)
                if preferred and edge.line not in preferred:
                    inc += PREFERENCE_PENALTY_M
                new_cost = cost + inc
                nxt = (edge.dest, edge.line)
                if new_cost < self._cost.get(nxt, float("inf")):
                    self._cost[nxt] = new_cost
                    self._dist[nxt] = self._dist[state] + edge.weight
                    self._transfers[nxt] = transfers
                    self._prev[nxt] = (state, edge)
                    pq.insert(new_cost, nxt)

        # Select the best state for every reachable station.
        for state, c in self._cost.items():
            station = state[0]
            if station not in self._best or c < self._cost[self._best[station]]:
                self._best[station] = state
        for station, state in self._best.items():
            self.dist_to[station] = self._dist[state]

    # ----- queries -----------------------------------------------------------
    def has_path(self, target) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            (nodes, edges) in start -> end order. ``nodes`` starts with the source
            and ends with ``target``; ``edges[i]`` goes from ``nodes[i]`` to
            ``nodes[i+1]``. Returns ([], []) if the target is unreachable.
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        nodes = [target]
        edges = []
        while state in self._prev:
            prev_state, edge = self._prev[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Number of line transfers on the chosen path to ``target`` (0 if unreachable)."""
        state = self._best.get(target)
        if state is None:
            return 0
        return self._transfers[state]
