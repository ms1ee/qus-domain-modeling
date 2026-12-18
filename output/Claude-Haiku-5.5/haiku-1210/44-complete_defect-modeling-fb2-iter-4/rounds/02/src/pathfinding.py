"""Dijkstra-based shortest path computation over the subway graph.

The search runs over states ``(station_number, line_last_travelled)``.
This allows transfers to be counted exactly, enforcing a maximum transfer
limit and evaluating a comprehensive cost that trades distance against
transfers. Transfer stations are naturally handled: a station number is
shared by all lines serving it, so changing lines there costs nothing
except the transfer count.
"""
from min_pq import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
SUPPORTED_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (metres) added for each transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0
# Equivalent distance (metres) added for travelling on a non-preferred line.
LINE_PREFERENCE_PENALTY_METERS = 300.0


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in SUPPORTED_MODES:
            raise ValueError(f"unsupported mode '{mode}'; choose from {', '.join(SUPPORTED_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class _Label:
    """Best known information for one search state."""

    __slots__ = ("state", "cost", "distance", "transfers", "key", "prev", "edge")

    def __init__(self, state, cost, distance, transfers, key, prev, edge):
        self.state = state          # (station number, line or None)
        self.cost = cost            # distance plus penalties (no transfer penalty)
        self.distance = distance    # real travelled distance in metres
        self.transfers = transfers  # number of line changes so far
        self.key = key              # priority tuple used by the queue
        self.prev = prev            # predecessor state
        self.edge = edge            # edge used to reach this state


class ShortestPath:
    """Single-source shortest path computed with Dijkstra's algorithm.

    Complexity is O((V+E) log V) using the binary-heap ``MinPQ``.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number {source}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}          # station number -> real distance (metres)
        self._labels = {}          # state -> _Label
        self._best = {}            # station number -> best state
        self._run()

    def _make_key(self, cost, transfers):
        """Build the priority tuple according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + transfers * TRANSFER_PENALTY_METERS, transfers)
        return (cost, transfers)

    def _run(self):
        start_state = (self.source, None)
        start = _Label(start_state, 0.0, 0.0, 0, self._make_key(0.0, 0), None, None)
        self._labels[start_state] = start

        pq = MinPQ()
        pq.insert(start.key, start_state)

        settled = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, line = state

            for edge in self._graph.adj(node):
                next_node = edge.other(node)
                next_state = (next_node, edge.line)
                if next_state in settled:
                    continue

                transfers = label.transfers
                if line is not None and line != edge.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = LINE_PREFERENCE_PENALTY_METERS

                cost = label.cost + edge.weight + penalty
                key = self._make_key(cost, transfers)
                existing = self._labels.get(next_state)
                if existing is not None and key >= existing.key:
                    continue

                self._labels[next_state] = _Label(
                    next_state, cost, label.distance + edge.weight,
                    transfers, key, state, edge)
                pq.insert(key, next_state)

        # Pick the best state for every reachable station.
        for state, label in self._labels.items():
            node = state[0]
            current = self._best.get(node)
            if current is None or label.key < self._labels[current].key:
                self._best[node] = state

        for node, state in self._best.items():
            self.dist_to[node] = self._labels[state].distance

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best

    def path_with_edges(self, target):
        """Return ``(station_numbers, edges)`` from the source to ``target``.

        ``station_numbers`` includes both endpoints; ``edges`` contains the
        edges between consecutive stations. Both lists are empty when the
        target is unreachable.
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        nodes = []
        edges = []
        label = self._labels[state]
        while True:
            nodes.append(label.state[0])
            if label.prev is None:
                break
            edges.append(label.edge)
            label = self._labels[label.prev]
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Number of line changes on the path to ``target`` (0 if unreachable)."""
        state = self._best.get(target)
        if state is None:
            return 0
        return self._labels[state].transfers
