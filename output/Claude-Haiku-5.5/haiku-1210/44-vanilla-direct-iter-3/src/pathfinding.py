"""Shortest path computation with Dijkstra's algorithm over the subway graph.

The search runs over states (station, arrival line). Tracking the arrival line
lets the algorithm count transfers exactly: a transfer happens whenever the
line used to leave a station differs from the line used to arrive there.
"""
import math

from minpq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Transfer cost used by comprehensive mode: about 5 minutes of travel time,
# converted with the estimate of 1.5 minutes per kilometer.
TRANSFER_PENALTY_M = 5.0 / 1.5 * 1000.0
# Extra cost (in meters-equivalent) for riding a line not in the preference list.
PREFERENCE_PENALTY_M = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [str(line).strip() for line in (preferred_lines or [])
                                if str(line).strip()]
        self.validate()

    def validate(self):
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError("unsupported mode %r; choose from %s"
                             % (self.mode, ", ".join(VALID_MODES)))
        if self.max_transfers is not None:
            if (isinstance(self.max_transfers, bool) or
                    not isinstance(self.max_transfers, int) or self.max_transfers < 0):
                raise ValueError("max_transfers must be a non-negative integer")


class ShortestPath:
    """Dijkstra-based path finder from a single source station.

    Attributes:
        source: source station number.
        config: the PathfindingConfig in use.
        dist_to: dict station number -> total distance (meters) of the chosen path.
    """

    def __init__(self, graph, source, config=None):
        self._graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.config.validate()
        if not graph.has_node(source):
            raise ValueError("source station %r is not in the graph" % (source,))

        self.dist_to = {}
        self._info = {}        # state -> (distance, transfers, penalty)
        self._prev = {}        # state -> (previous state, Edge) or None
        self._best = {}        # station number -> best state
        self._transfers_to = {}
        self._run()

    # ----- ranking -----
    def _rank(self, distance, transfers, penalty):
        """Return the comparable cost tuple of a partial path for the active mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + penalty + TRANSFER_PENALTY_M * transfers, transfers)
        return (distance + penalty, transfers)

    # ----- Dijkstra over (station, line) states -----
    def _run(self):
        graph = self._graph
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start = (self.source, None)
        self._info = {start: (0.0, 0, 0.0)}
        self._prev = {start: None}
        pq = MinPQ()
        pq.insert(self._rank(0.0, 0, 0.0), start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            dist, transfers, penalty = self._info[state]

            for edge in graph.adj(node):
                nxt = edge.other(node)
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue
                new_dist = dist + edge.distance
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += PREFERENCE_PENALTY_M
                rank = self._rank(new_dist, new_transfers, new_penalty)
                old = self._info.get(new_state)
                if old is None or rank < self._rank(*old):
                    self._info[new_state] = (new_dist, new_transfers, new_penalty)
                    self._prev[new_state] = (state, edge)
                    pq.insert(rank, new_state)

        # Choose, for every station, the best state reached there.
        best = {}
        for state, values in self._info.items():
            node = state[0]
            rank = self._rank(*values)
            if node not in best or rank < best[node][0]:
                best[node] = (rank, state)
        self._best = {node: state for node, (_, state) in best.items()}
        self.dist_to = {node: self._info[state][0] for node, state in self._best.items()}
        self._transfers_to = {node: self._info[state][1] for node, state in self._best.items()}

    # ----- queries -----
    def has_path(self, target):
        """Return True if `target` is reachable under the configured constraints."""
        return target in self._best

    def path_with_edges(self, target):
        """Return (station numbers, edges) of the chosen path to `target`.

        Returns ([], []) if the target is unreachable.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        nodes = []
        edges = []
        while True:
            nodes.append(state[0])
            link = self._prev[state]
            if link is None:
                break
            state, edge = link
            edges.append(edge)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the path to `target` (-1 if unreachable)."""
        return self._transfers_to.get(target, -1)

    def distance_to(self, target):
        """Return the path distance in meters to `target` (inf if unreachable)."""
        return self.dist_to.get(target, math.inf)
