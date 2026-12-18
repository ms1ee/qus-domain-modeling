"""Path computation on the subway network.

Dijkstra's algorithm is run on a state graph whose states are
(station, arriving line, number of transfers so far). This allows the
search to honour a maximum transfer limit and to count transfers exactly
at multi-line interchange stations. The priority queue is a binary heap,
giving O((V+E) log V) behaviour for the underlying graph.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost (in meters) equivalent of one transfer, used by the comprehensive mode.
TRANSFER_PENALTY_METERS = 1500.0
# Soft penalty (in meters) added for each segment not on a preferred line.
PREFERENCE_PENALTY_METERS = 2000.0
# Transfer cap used when no maximum is configured (keeps the search bounded).
DEFAULT_TRANSFER_CAP = 10


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (soft preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}'; valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        if preferred_lines is None:
            preferred_lines = []
        elif isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)


class MinPQ:
    """Min priority queue implemented on top of a binary heap (heapq).

    Items with equal keys are served in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert item with priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min(self):
        """Return the item with the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min from an empty priority queue")
        return self._heap[0][2]

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Args:
        graph: a models.Graph instance.
        source: station number of the starting station.
        config: optional PathfindingConfig (defaults to shortest distance).

    Attributes:
        dist_to: dict station number -> physical distance (meters) along the
            optimal path found for that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source!r} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._labels = {}   # state -> cost tuple
        self._phys = {}     # state -> physical distance (meters)
        self._pen = {}      # state -> accumulated preference penalty
        self._prev = {}     # state -> (previous state, Edge)
        self._best = {}     # station number -> best settled state
        self._run()

    def _cost(self, phys, pen, transfers):
        """Cost tuple of a state according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, phys + pen)
        if mode == MODE_COMPREHENSIVE:
            return (phys + pen + TRANSFER_PENALTY_METERS * transfers, transfers)
        return (phys + pen, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm over the (station, line, transfers) states."""
        cfg = self.config
        cap = cfg.max_transfers if cfg.max_transfers is not None else DEFAULT_TRANSFER_CAP
        preferred = set(cfg.preferred_lines)

        start = (self.source, None, 0)
        self._phys[start] = 0.0
        self._pen[start] = 0.0
        self._labels[start] = self._cost(0.0, 0.0, 0)

        pq = MinPQ()
        pq.insert(self._labels[start], start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line, transfers = state
            if node not in self._best:
                # The first settled state of a station is its optimal state.
                self._best[node] = state
                self.dist_to[node] = self._phys[state]

            phys = self._phys[state]
            pen = self._pen[state]
            for edge in self.graph.adj(node):
                nt = transfers + (1 if line is not None and line != edge.line else 0)
                if nt > cap:
                    continue
                nstate = (edge.dest, edge.line, nt)
                if nstate in settled:
                    continue
                nphys = phys + edge.weight
                npen = pen
                if preferred and edge.line not in preferred:
                    npen += PREFERENCE_PENALTY_METERS
                ncost = self._cost(nphys, npen, nt)
                old = self._labels.get(nstate)
                if old is None or ncost < old:
                    self._labels[nstate] = ncost
                    self._phys[nstate] = nphys
                    self._pen[nstate] = npen
                    self._prev[nstate] = (state, edge)
                    pq.insert(ncost, nstate)

    def has_path_to(self, target):
        """Return True if target is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """Return the optimal path to target.

        Returns:
            (nodes, edges): nodes is the list of station numbers from source to
            target (inclusive); edges is the list of Edge objects traversed.
            If target is unreachable, returns ([], []).
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        edges = []
        while state in self._prev:
            prev_state, edge = self._prev[state]
            edges.append(edge)
            state = prev_state
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the optimal path to target.

        Returns 0 for the source itself or for unreachable targets.
        """
        if target not in self._best:
            return 0
        return self._best[target][2]
