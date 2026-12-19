"""
Shortest path computation on the subway graph.

Dijkstra's algorithm is run with a heap-based MinPQ over search states
(station, arrival line). Keeping the arrival line in the state makes transfer
counting exact: a path that arrives on a different line may enable fewer
future transfers, so it must not be discarded at the station level.

Query modes (search cost is compared lexicographically):

* ``shortest_distance``: minimise the number of stations passed, then the
  physical distance in meters.
* ``least_transfer``:    minimise the number of transfers, then the number of
  stations passed, then the physical distance in meters.
* ``comprehensive``:     minimise physical distance plus a fixed penalty per
  transfer (composite score).

Optional constraints:

* ``max_transfers``: states whose transfer count would exceed this limit
  are not explored.
* ``preferred_lines``: an edge on a line outside the preferred set is
  penalised in the search cost (one extra unit in the primary criterion for
  the first two modes, a fixed meters-equivalent penalty in comprehensive
  mode). The reported physical distance is never altered by the penalty.

All connections are directed exactly as listed in the network graph.
"""

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score penalty (meters-equivalent) for each transfer.
TRANSFER_PENALTY_M = 1000
# Composite-score penalty (meters-equivalent) for edges off the preferred lines.
LINE_PREFERENCE_PENALTY_M = 2000


class NoPathError(Exception):
    """Raised when no path exists under the given constraints."""


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        """
        Args:
            mode: One of VALID_MODES.
            max_transfers: None for no limit, otherwise a non-negative int.
            preferred_lines: Optional list of line names to prefer.
        """
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Single-source shortest paths computed with Dijkstra's algorithm."""

    def __init__(self, graph, source, config=None):
        """
        Args:
            graph: models.Graph instance (directed).
            source: Station number of the origin.
            config: Optional PathfindingConfig (defaults to shortest distance).
        """
        if not graph.has_vertex(source):
            raise ValueError(f"Source vertex {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self._start = (source, None)

        # Per search state (station, arrival_line):
        self._cost = {}
        self._dist = {}
        self._trans = {}
        self._edge_to = {}
        self._parent = {}
        # Per station: best state (lowest cost) found when the station was settled.
        self._best = {}
        # Public: station number -> physical distance (meters) of the best path.
        self.dist_to = {}

        self._run()

    # ----- core algorithm ----------------------------------------------------
    def _zero_cost(self):
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (0, 0, 0)
        if mode == MODE_SHORTEST_DISTANCE:
            return (0, 0)
        return 0

    def _compute_cost(self, cost_v, edge, transfer_added, new_transfers, off_preference):
        """Compute the search cost of extending a path by one edge."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (
                new_transfers,
                cost_v[1] + 1 + off_preference,
                cost_v[2] + edge.weight,
            )
        if mode == MODE_SHORTEST_DISTANCE:
            return (
                cost_v[0] + 1 + off_preference,
                cost_v[1] + edge.weight,
            )
        cost = cost_v + edge.weight
        if off_preference:
            cost += LINE_PREFERENCE_PENALTY_M
        if transfer_added:
            cost += TRANSFER_PENALTY_M
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm over (station, arrival line) states."""
        config = self.config
        start_cost = self._zero_cost()
        self._cost[self._start] = start_cost
        self._dist[self._start] = 0
        self._trans[self._start] = 0

        pq = MinPQ()
        pq.insert(start_cost, self._start)
        done = set()

        while not pq.is_empty():
            cost_v, state = pq.del_min()
            if state in done or cost_v != self._cost[state]:
                continue  # stale queue entry
            done.add(state)
            v, arrival = state

            if v not in self._best:
                self._best[v] = state
                self.dist_to[v] = self._dist[state]

            for edge in self.graph.adj(v):
                # A transfer occurs when the outgoing line differs from the
                # line on which the station was reached.
                transfer_added = arrival is not None and edge.line != arrival
                new_transfers = self._trans[state] + (1 if transfer_added else 0)
                if config.max_transfers is not None and new_transfers > config.max_transfers:
                    continue

                off_preference = 0
                if config.preferred_lines and edge.line not in config.preferred_lines:
                    off_preference = 1

                nxt = (edge.dest, edge.line)
                if nxt in done:
                    continue
                new_cost = self._compute_cost(
                    cost_v, edge, transfer_added, new_transfers, off_preference
                )
                if nxt not in self._cost or new_cost < self._cost[nxt]:
                    self._cost[nxt] = new_cost
                    self._dist[nxt] = self._dist[state] + edge.weight
                    self._trans[nxt] = new_transfers
                    self._edge_to[nxt] = edge
                    self._parent[nxt] = state
                    pq.insert(new_cost, nxt)

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target):
        """Return True if target is reachable under the current constraints."""
        return target in self._best

    def _require_reachable(self, target):
        if not self.has_path_to(target):
            raise NoPathError(f"No path to station {target!r} under the current constraints")

    def path_with_edges(self, target):
        """
        Reconstruct the path from the source to target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects along the path)

        Raises:
            NoPathError: If target is unreachable.
        """
        self._require_reachable(target)
        state = self._best[target]
        edges = []
        while state != self._start:
            edges.append(self._edge_to[state])
            state = self._parent[state]
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target."""
        self._require_reachable(target)
        return self._trans[self._best[target]]
