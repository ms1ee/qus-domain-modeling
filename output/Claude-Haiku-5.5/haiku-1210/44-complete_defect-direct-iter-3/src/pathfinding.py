"""
Shortest path computation for the Beijing Subway network.

Implements Dijkstra's algorithm with a binary-heap priority queue
(``priority_queue.MinPQ``), giving O((V+E) log V) behaviour.

The search runs over states ``(station, arriving_line, transfers_so_far)``.
This makes transfer counting exact, allows enforcing a maximum transfer
limit, and correctly handles multi-line interchange stations: changing
lines at a station is modelled as a state change that adds one transfer.

Search modes (``PathfindingConfig.mode``):
  - shortest_distance: minimise total distance (meters), then transfers.
  - least_transfer:    minimise number of transfers, then distance.
  - comprehensive:     minimise distance + TRANSFER_PENALTY_METERS per transfer.

Line preference (``preferred_lines``) is used as a final tie-breaker: among
otherwise equal routes, the one using more preferred-line segments wins.
"""

from priority_queue import MinPQ

# Equivalent distance penalty (meters) per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Upper bound on transfers explored when no maximum is configured.
MAX_TRANSFERS_CAP = 10


class PathfindingConfig:
    """Configuration of a path query."""

    MODES = ("shortest_distance", "least_transfer", "comprehensive")

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        """
        Args:
            mode: One of ``MODES``.
            max_transfers: Maximum allowed transfers, or None for no limit.
            preferred_lines: List of preferred line names (may be empty).

        Raises:
            ValueError: If the mode or max_transfers is invalid.
        """
        if mode not in self.MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(self.MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class _Label:
    """Best known label for one search state."""

    __slots__ = ("key", "distance", "transfers", "nonpreferred", "prev", "edge")

    def __init__(self, key, distance, transfers, nonpreferred, prev, edge):
        self.key = key
        self.distance = distance
        self.transfers = transfers
        self.nonpreferred = nonpreferred
        self.prev = prev      # predecessor state tuple, or None for the source
        self.edge = edge      # Edge used to arrive at this state, or None


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station."""

    def __init__(self, graph, source, config=None):
        """
        Args:
            graph: models.Graph instance.
            source: Station number of the starting station.
            config: PathfindingConfig, defaults to shortest-distance mode.
        """
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        # Station number -> distance (meters) of the optimal route found.
        self.dist_to = {}
        self._labels = {}
        self._best = {}
        self._search()

    def _key(self, distance, transfers, nonpreferred):
        """Build the lexicographic cost key for the configured mode."""
        mode = self.config.mode
        if mode == "least_transfer":
            main = (transfers, distance)
        elif mode == "comprehensive":
            main = (distance + TRANSFER_PENALTY_METERS * transfers,)
        else:
            main = (distance, transfers)
        return main + (nonpreferred,)

    def _search(self):
        """Run Dijkstra's algorithm over (station, line, transfers) states."""
        cfg = self.config
        cap = MAX_TRANSFERS_CAP if cfg.max_transfers is None else cfg.max_transfers
        preferred = set(cfg.preferred_lines)
        labels = self._labels

        start = (self.source, None, 0)
        labels[start] = _Label(self._key(0.0, 0, 0), 0.0, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(start, labels[start].key)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            station, line, transfers = state
            label = labels[state]

            for edge in self.graph.adjacent(station):
                nxt = edge.other(station)
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if new_transfers > cap:
                    continue
                nstate = (nxt, edge.line, new_transfers)
                if nstate in settled:
                    continue
                new_distance = label.distance + edge.weight
                nonpreferred = label.nonpreferred
                if preferred and edge.line not in preferred:
                    nonpreferred += 1
                key = self._key(new_distance, new_transfers, nonpreferred)
                old = labels.get(nstate)
                if old is None or key < old.key:
                    labels[nstate] = _Label(key, new_distance, new_transfers,
                                            nonpreferred, state, edge)
                    pq.insert(nstate, key)

        # Select the best final state for each station.
        for state, label in labels.items():
            station = state[0]
            current = self._best.get(station)
            if current is None or label.key < labels[current].key:
                self._best[station] = state
        for station, state in self._best.items():
            self.dist_to[station] = labels[state].distance

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """
        Return the optimal route to ``target`` by backtracking.

        Returns:
            (stations, edges): ``stations`` is the list of station numbers from
            source to target (inclusive); ``edges`` is the list of Edge objects
            traversed between consecutive stations. Both are empty lists when
            the target is unreachable.
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        while state is not None:
            label = self._labels[state]
            stations.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal route to ``target``."""
        state = self._best.get(target)
        if state is None:
            return 0
        return self._labels[state].transfers
