"""
Shortest path computation on the subway graph.

Dijkstra's algorithm is run with a heap-based MinPQ. Three query modes are
supported:

* ``shortest_distance``: minimise the total distance in meters.
* ``least_transfer``:    minimise the number of transfers, then the distance.
* ``comprehensive``:     minimise distance plus a fixed penalty per transfer.

Optional constraints:

* ``max_transfers``: edges that would exceed this number of transfers are
  not explored.
* ``preferred_lines``: edges on other lines receive a penalty in the
  search cost (the reported distance is never altered by the penalty).

Transfer counting uses the line of the arriving edge at each station. The
search state is per station, so transfer counts are exact for the path that
is returned, but the result is a heuristic optimum in the presence of
transfer-dependent costs.
"""

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score penalty (in meters-equivalent) for each transfer.
TRANSFER_PENALTY_M = 1000
# Search-cost penalty (in meters-equivalent) for edges off the preferred lines.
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
            graph: models.Graph instance.
            source: Station number of the origin.
            config: Optional PathfindingConfig (defaults to shortest distance).
        """
        if not graph.has_vertex(source):
            raise ValueError(f"Source vertex {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()

        # Total physical distance (meters) along the chosen path.
        self.dist_to = {}
        # Comparable search cost per station.
        self._cost = {}
        # Number of transfers along the chosen path.
        self._transfers = {}
        # Line used to arrive at each station.
        self._line = {}
        # Edge used to arrive at each station (for backtracking).
        self._edge_to = {}

        self._run()

    # ----- core algorithm ----------------------------------------------------
    def _zero_cost(self):
        if self.config.mode == MODE_LEAST_TRANSFER:
            return (0, 0)
        return 0

    def _compute_cost(self, cost_v, edge, transfer_added, new_transfers, extra):
        """Compute the search cost of reaching edge.dest through edge."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (new_transfers, cost_v[1] + edge.weight + extra)
        cost = cost_v + edge.weight + extra
        if mode == MODE_COMPREHENSIVE and transfer_added:
            cost += TRANSFER_PENALTY_M
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm from the source."""
        config = self.config
        start_cost = self._zero_cost()
        self._cost[self.source] = start_cost
        self.dist_to[self.source] = 0
        self._transfers[self.source] = 0
        self._line[self.source] = None

        pq = MinPQ()
        pq.insert(start_cost, self.source)
        done = set()

        while not pq.is_empty():
            cost_v, v = pq.del_min()
            if v in done or cost_v != self._cost[v]:
                continue  # stale queue entry
            done.add(v)

            for edge in self.graph.adj(v):
                w = edge.dest
                if w in done:
                    continue

                # A transfer happens when the next edge's line differs from the
                # line used to arrive at v (the source has no arrival line).
                arrival_line = self._line[v]
                transfer_added = arrival_line is not None and edge.line != arrival_line
                new_transfers = self._transfers[v] + (1 if transfer_added else 0)

                if config.max_transfers is not None and new_transfers > config.max_transfers:
                    continue

                extra = 0
                if config.preferred_lines and edge.line not in config.preferred_lines:
                    extra = LINE_PREFERENCE_PENALTY_M

                new_cost = self._compute_cost(cost_v, edge, transfer_added, new_transfers, extra)
                if w not in self._cost or new_cost < self._cost[w]:
                    self._cost[w] = new_cost
                    self.dist_to[w] = self.dist_to[v] + edge.weight
                    self._transfers[w] = new_transfers
                    self._line[w] = edge.line
                    self._edge_to[w] = edge
                    pq.insert(new_cost, w)

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target):
        """Return True if target is reachable under the current constraints."""
        return target in self._cost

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
        nodes = [target]
        edges = []
        current = target
        while current != self.source:
            edge = self._edge_to[current]
            edges.append(edge)
            nodes.append(edge.source)
            current = edge.source
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to target."""
        self._require_reachable(target)
        return self._transfers[target]
