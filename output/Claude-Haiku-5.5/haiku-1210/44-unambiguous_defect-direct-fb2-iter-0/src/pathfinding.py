"""
Shortest path computation for the subway network.

Dijkstra's algorithm is run over states ``(station number, arriving line)``
so that line changes (transfers) can be counted and limited. A binary heap
(``MinPQ``) gives the O((V+E) log V) running time required by the PRD.

Supported modes:
    shortest_distance: minimise total distance in meters.
    least_transfer:    minimise number of transfers first, then distance.
    comprehensive:     distance plus a penalty per transfer.

Optional line preference adds a penalty to edges that are not on a preferred
line, and ``max_transfers`` prunes any path exceeding the transfer limit.
"""

from minpq import MinPQ

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Cost added per transfer in comprehensive mode (in meter-equivalents).
TRANSFER_PENALTY_COMPREHENSIVE = 1500.0
# Cost added per transfer in least_transfer mode; large enough to dominate distance.
TRANSFER_PENALTY_LEAST_TRANSFER = 1.0e9
# Cost added to edges that are not on a preferred line (meter-equivalents).
LINE_PREFERENCE_PENALTY = 800.0


class PathNotFoundError(ValueError):
    """Raised when no path exists between two stations under the constraints."""


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def validate(self):
        """Validate the configuration.

        Raises:
            ValueError: If the mode or the transfer limit is invalid.
        """
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"unsupported mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class _Label:
    """Best known information for a search state."""

    __slots__ = ("cost", "distance", "transfers", "prev", "edge")

    def __init__(self, cost, distance, transfers, prev, edge):
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source shortest paths over a subway ``Graph``.

    Attributes:
        dist_to: dict mapping reachable station number to the actual distance
            in meters of the chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number: {source}")

        self._labels = {}
        self._best = {}
        self.dist_to = {}
        self._run()

    def _step_cost(self, edge, transfer):
        """Return the optimisation cost of traversing ``edge``."""
        mode = self.config.mode
        cost = float(edge.weight)
        if mode == "least_transfer":
            cost += transfer * TRANSFER_PENALTY_LEAST_TRANSFER
        elif mode == "comprehensive":
            cost += transfer * TRANSFER_PENALTY_COMPREHENSIVE
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += LINE_PREFERENCE_PENALTY
        return cost

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        start_state = (self.source, None)
        self._labels[start_state] = _Label(0.0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(0.0, start_state)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            key, state = pq.del_min()
            label = self._labels[state]
            if key > label.cost:
                continue  # stale queue entry

            node, line = state
            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                transfer = 1 if (line is not None and edge.line != line) else 0
                transfers = label.transfers + transfer
                if max_transfers is not None and transfers > max_transfers:
                    continue

                cost = label.cost + self._step_cost(edge, transfer)
                next_state = (nxt, edge.line)
                existing = self._labels.get(next_state)
                if existing is None or cost < existing.cost:
                    self._labels[next_state] = _Label(
                        cost, label.distance + edge.distance, transfers, state, edge)
                    pq.insert(cost, next_state)

        # Pick the best state for each station.
        for state, label in self._labels.items():
            node = state[0]
            current = self._best.get(node)
            if current is None or label.cost < self._labels[current].cost:
                self._best[node] = state

        self.dist_to = {node: self._labels[state].distance
                        for node, state in self._best.items()}

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def _best_label(self, target):
        state = self._best.get(target)
        if state is None:
            raise PathNotFoundError(f"no path to station number {target} under the given constraints")
        return state, self._labels[state]

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            tuple: ``(nodes, edges)`` where ``nodes`` is a list of station
            numbers from the source to the target and ``edges`` is the list of
            Edge objects traversed (``len(edges) == len(nodes) - 1``).

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        state, _ = self._best_label(target)
        nodes = []
        edges = []
        guard = len(self._labels) + 1
        while state is not None:
            guard -= 1
            if guard < 0:
                raise RuntimeError("path reconstruction did not terminate")
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the chosen path to ``target``."""
        _, label = self._best_label(target)
        return label.transfers

    def get_distance(self, target):
        """Return the distance in meters of the chosen path to ``target``."""
        _, label = self._best_label(target)
        return label.distance
