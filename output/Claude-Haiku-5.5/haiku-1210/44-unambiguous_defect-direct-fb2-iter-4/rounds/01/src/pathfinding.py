"""Shortest path computation (Dijkstra with a binary-heap priority queue).

Search states are triples ``(station, arrival_line, transfers_so_far)``.
Tracking the arrival line lets the search count line changes (transfers),
and tracking the number of transfers lets it enforce ``max_transfers``
exactly. The per-edge cost depends on the query mode:

- ``shortest_distance``: cost = actual distance (meters).
- ``least_transfer``: cost = transfers * LEAST_TRANSFER_WEIGHT + distance,
  i.e. fewest transfers first, then shortest distance.
- ``comprehensive``: cost = distance + TRANSFER_PENALTY_COMPREHENSIVE_M per
  transfer, a balance between distance and convenience.

For every mode, edges that do not belong to the preferred lines receive
PREFERENCE_PENALTY_M when a line preference is configured.
"""

from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

DEFAULT_MAX_TRANSFERS = 6
MAX_ALLOWED_TRANSFERS = 20

# Cost (in meters-equivalent) of one transfer in comprehensive mode.
TRANSFER_PENALTY_COMPREHENSIVE_M = 800
# Dominant cost of one transfer in least_transfer mode (bigger than any
# realistic total network distance so transfers are minimised first).
LEAST_TRANSFER_WEIGHT = 100_000_000
# Extra cost per edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 300


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of line changes allowed.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE,
                 max_transfers=DEFAULT_MAX_TRANSFERS, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown query mode '{self.mode}', "
                             f"expected one of {', '.join(VALID_MODES)}")
        if (isinstance(self.max_transfers, bool)
                or not isinstance(self.max_transfers, int)):
            raise ValueError("max_transfers must be an integer")
        if not 0 <= self.max_transfers <= MAX_ALLOWED_TRANSFERS:
            raise ValueError(f"max_transfers must be between 0 and "
                             f"{MAX_ALLOWED_TRANSFERS}")

    def transfer_cost_weight(self):
        """Return the cost added for every line change under this mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_WEIGHT
        if self.mode == MODE_COMPREHENSIVE:
            return TRANSFER_PENALTY_COMPREHENSIVE_M
        return 0


class ShortestPath:
    """Single-source shortest path search over a :class:`models.Graph`.

    Attributes:
        graph: The graph searched.
        source: Source station number.
        config: The PathfindingConfig used.
        dist_to: ``{station number: distance in meters}`` of the chosen path
            to each reachable station (the source maps to 0).
    """

    def __init__(self, graph, source, config=None):
        if config is None:
            config = PathfindingConfig()
        config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config
        self.dist_to = {}
        self._cost_of = {}
        self._dist_of = {}
        self._parent_of = {}
        self._best_state = {}
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line, transfers) states."""
        cfg = self.config
        max_transfers = cfg.max_transfers
        transfer_cost = cfg.transfer_cost_weight()
        preferred = set(cfg.preferred_lines)

        start = (self.source, None, 0)
        cost_of = {start: 0}
        dist_of = {start: 0}
        parent_of = {start: None}

        pq = MinPQ()
        pq.insert(0, start)
        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > cost_of[state]:
                continue  # stale queue entry
            node, line, transfers = state
            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                if line is None or edge.line == line:
                    new_transfers = transfers
                    extra = 0
                else:
                    new_transfers = transfers + 1
                    if new_transfers > max_transfers:
                        continue
                    extra = transfer_cost
                penalty = 0
                if preferred and edge.line not in preferred:
                    penalty = PREFERENCE_PENALTY_M
                new_cost = cost + edge.weight + penalty + extra
                new_state = (nxt, edge.line, new_transfers)
                old = cost_of.get(new_state)
                if old is None or new_cost < old:
                    cost_of[new_state] = new_cost
                    dist_of[new_state] = dist_of[state] + edge.weight
                    parent_of[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Pick, for every station, the best state reached there.
        best = {}
        for state, c in cost_of.items():
            node = state[0]
            current = best.get(node)
            if current is None or (c, dist_of[state]) < (cost_of[current], dist_of[current]):
                best[node] = state

        self._cost_of = cost_of
        self._dist_of = dist_of
        self._parent_of = parent_of
        self._best_state = best
        self.dist_to = {node: dist_of[state] for node, state in best.items()}

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` is the list of
            station numbers from source to target (inclusive) and ``edges``
            is the list of Edge objects between consecutive stations.
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            parent = self._parent_of[state]
            if parent is None:
                break
            prev_state, edge = parent
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to ``target``."""
        _, edges = self.path_with_edges(target)
        count = 0
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                count += 1
        return count
