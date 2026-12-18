"""Shortest path computation with Dijkstra's algorithm over the subway graph.

The search runs over labelled states (station, arriving line, transfers so far) so
that line changes (transfers) can be counted and limited correctly. The optimisation
cost depends on the mode:

* shortest_distance : cost = travelled distance (meters)
* least_transfer    : cost = transfers * LEAST_TRANSFER_WEIGHT_METERS + distance
* comprehensive     : cost = distance + transfers * TRANSFER_PENALTY_METERS

When preferred lines are configured, every edge that is not on a preferred line adds
LINE_PREFERENCE_PENALTY_METERS to the cost (soft preference). The reported ``dist_to``
values always contain the real travelled distance in meters.
"""
from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

TRANSFER_PENALTY_METERS = 1000.0
LEAST_TRANSFER_WEIGHT_METERS = 1.0e9
LINE_PREFERENCE_PENALTY_METERS = 300.0
# Upper bound on transfers explored when no explicit maximum is configured.
DEFAULT_TRANSFER_CAP = 12


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum number of transfers allowed, or None for no explicit limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown path query mode '{self.mode}'")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")


class ShortestPath:
    """Single-source optimal path computation.

    Args:
        graph: the models.Graph to search.
        source: station number of the starting station.
        config: PathfindingConfig; defaults to shortest-distance mode with no limits.

    Attributes:
        dist_to: dict mapping reachable station numbers to the travelled distance (meters)
            of the optimal path found for them.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()

        self.dist_to = {}
        self._cost = {}       # state -> optimisation cost
        self._dist = {}       # state -> travelled distance (meters)
        self._edge_to = {}    # state -> (previous state, Edge)
        self._best_state = {}  # station number -> best final state
        self._run()

    # ------------------------------------------------------------------ #
    # Core algorithm
    # ------------------------------------------------------------------ #
    def _edge_cost(self, edge, is_transfer):
        """Optimisation cost of traversing ``edge``."""
        cost = float(edge.distance)
        mode = self.config.mode
        if is_transfer:
            if mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT_METERS
            elif mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_METERS
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += LINE_PREFERENCE_PENALTY_METERS
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm with a priority queue (O((V+E) log V) per state layer)."""
        if not self.graph.has_node(self.source):
            return

        cfg = self.config
        cap = cfg.max_transfers if cfg.max_transfers is not None else DEFAULT_TRANSFER_CAP

        start = (self.source, None, 0)  # (station, arriving line, transfers)
        self._cost[start] = 0.0
        self._dist[start] = 0.0
        pq = MinPQ()
        pq.insert(0.0, start)
        done = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            node, line, transfers = state
            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                # Boarding a different line than the one just used is a transfer.
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + 1 if is_transfer else transfers
                if new_transfers > cap:
                    continue

                nstate = (nxt, edge.line, new_transfers)
                if nstate in done:
                    continue

                new_cost = cost + self._edge_cost(edge, is_transfer)
                old_cost = self._cost.get(nstate)
                if old_cost is None or new_cost < old_cost:
                    self._cost[nstate] = new_cost
                    self._dist[nstate] = self._dist[state] + edge.distance
                    self._edge_to[nstate] = (state, edge)
                    pq.insert(new_cost, nstate)

        # Pick the best labelled state for every reached station.
        for state, cost in self._cost.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or cost < self._cost[best]:
                self._best_state[node] = state

        self.dist_to = {node: self._dist[state] for node, state in self._best_state.items()}

    # ------------------------------------------------------------------ #
    # Public queries
    # ------------------------------------------------------------------ #
    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return (station numbers, edges) of the optimal path from source to target.

        The station list starts with the source and ends with the target; the edge list
        has one fewer element. Returns ([], []) if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []

        nodes = [state[0]]
        edges = []
        while state in self._edge_to:
            prev, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev[0])
            state = prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes along the optimal path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for i in range(1, len(edges)) if edges[i].line != edges[i - 1].line)
