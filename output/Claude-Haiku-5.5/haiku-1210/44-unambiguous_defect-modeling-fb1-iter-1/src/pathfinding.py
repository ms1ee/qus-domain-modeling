"""Dijkstra-based shortest path computation over the subway graph.

The search runs on an expanded state space ``(station, arriving line, transfers)``
so that transfer counts and line changes can be handled exactly. Edge costs are
tuples compared lexicographically, which lets one implementation serve three modes:

* ``shortest_distance``: minimise the total distance in meters.
* ``least_transfer``: minimise the number of transfers, then the distance.
* ``comprehensive``: minimise distance plus a fixed penalty per transfer.

Line preferences add a penalty to every edge that is not on a preferred line.
"""
from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)
DEFAULT_MODE = MODE_COMPREHENSIVE
# Mode used by ShortestPath when no configuration is supplied.
SHORTEST_PATH_DEFAULT_MODE = MODE_SHORTEST_DISTANCE

# Equivalent distance (meters) charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Equivalent distance (meters) charged for each edge not on a preferred line.
PREFERENCE_PENALTY_METERS = 500.0


class PathfindingError(Exception):
    """Raised for invalid configuration or invalid path computation requests."""


class NoPathError(PathfindingError):
    """Raised when a path is explicitly required but does not exist."""


def normalize_line(name):
    """Normalize a line name for case-insensitive comparison."""
    return " ".join(str(name).split()).casefold()


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=DEFAULT_MODE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise PathfindingError(
                f"Unsupported mode '{mode}', choose one of: {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise PathfindingError("max_transfers must be an integer")
            if max_transfers < 0:
                raise PathfindingError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = [line for line in (preferred_lines or []) if line]

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class _Label:
    """Best known information about one search state."""

    __slots__ = ("cost", "weighted", "distance", "transfers", "prev", "edge")

    def __init__(self, cost, weighted, distance, transfers, prev, edge):
        self.cost = cost              # comparable tuple used by the priority queue
        self.weighted = weighted      # distance plus preference penalties (meters)
        self.distance = distance      # real travelled distance (meters)
        self.transfers = transfers    # number of line changes so far
        self.prev = prev              # previous state key or None
        self.edge = edge              # edge used to reach this state or None


class ShortestPath:
    """Dijkstra shortest path computation from a single source station.

    Attributes:
        dist_to: dict mapping station number to the real distance (meters) of
            the best path found to it.
        edge_to: dict mapping station number to the last edge of its best path.
        mode: the query mode in use.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise PathfindingError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        if config is None:
            config = PathfindingConfig(mode=SHORTEST_PATH_DEFAULT_MODE)
        self.config = config
        self.mode = self.config.mode
        self.dist_to = {}
        self.edge_to = {}
        self._preferred = {normalize_line(line) for line in self.config.preferred_lines}
        self._labels = {}
        self._best_state = {}
        self._compute()

    # ------------------------------------------------------------------
    # Cost model
    # ------------------------------------------------------------------
    def _cost(self, weighted, transfers):
        """Build the comparable cost tuple for the configured mode."""
        if self.mode == MODE_SHORTEST_DISTANCE:
            return (weighted,)
        if self.mode == MODE_LEAST_TRANSFER:
            return (transfers, weighted)
        return (weighted + TRANSFER_PENALTY_METERS * transfers,)

    def _preference_penalty(self, edge):
        """Penalty applied to edges that are not on a preferred line."""
        if self._preferred and normalize_line(edge.line) not in self._preferred:
            return PREFERENCE_PENALTY_METERS
        return 0.0

    def _state_key(self, node, line, transfers):
        """Build the search state key; transfers are part of the key only when limited."""
        if self.config.max_transfers is None:
            return (node, line, 0)
        return (node, line, transfers)

    # ------------------------------------------------------------------
    # Dijkstra main loop
    # ------------------------------------------------------------------
    def _compute(self):
        start_state = (self.source, None, 0)
        start_label = _Label(self._cost(0.0, 0), 0.0, 0.0, 0, None, None)
        self._labels[start_state] = start_label

        queue = MinPQ()
        queue.insert(start_label.cost, start_state)
        max_transfers = self.config.max_transfers

        while not queue.is_empty():
            cost, state = queue.pop_with_priority()
            label = self._labels[state]
            if cost != label.cost:
                continue  # stale queue entry
            node, line_in, _ = state

            for edge in self.graph.neighbors(node):
                next_node = edge.other(node)
                transfers = label.transfers
                if line_in is not None and edge.line != line_in:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                weighted = label.weighted + edge.distance + self._preference_penalty(edge)
                distance = label.distance + edge.distance
                new_cost = self._cost(weighted, transfers)
                next_state = self._state_key(next_node, edge.line, transfers)

                existing = self._labels.get(next_state)
                if existing is None or new_cost < existing.cost:
                    self._labels[next_state] = _Label(
                        new_cost, weighted, distance, transfers, state, edge
                    )
                    queue.insert(new_cost, next_state)

        self._select_best_states()

    def _select_best_states(self):
        """Choose, for every station, the cheapest state reaching it."""
        for state, label in self._labels.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or label.cost < self._labels[current].cost:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            label = self._labels[state]
            self.dist_to[node] = label.distance
            if label.edge is not None:
                self.edge_to[node] = label.edge

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------
    def has_path(self, target):
        """True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the stations and edges of the best path from source to target.

        Returns:
            (list of station numbers from source to target, list of Edge objects).
            Both lists are empty when the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``.

        Returns 0 when the target is unreachable.
        """
        if target not in self._best_state:
            return 0
        return self._labels[self._best_state[target]].transfers
