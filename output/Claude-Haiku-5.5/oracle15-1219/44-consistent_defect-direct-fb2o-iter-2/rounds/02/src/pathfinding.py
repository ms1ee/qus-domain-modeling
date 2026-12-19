"""Path calculation for the subway network.

Implements:
  * MinPQ: a binary-heap based minimum priority queue.
  * PathfindingConfig: query mode, transfer limit and line preference settings.
  * ShortestPath: Dijkstra's algorithm with path backtracking.

Dijkstra runs over states (station, arriving line). This makes transfer counting
exact: a transfer is counted whenever consecutive edges belong to different lines.

Modes:
  * shortest_distance: minimize total distance (meters).
  * least_transfer: minimize transfers first, distance second.
  * comprehensive: minimize distance plus a transfer penalty (about 5 minutes per
    transfer, expressed in meters at 1.5 minutes per kilometer).

Line preference: edges not on the preferred lines carry a small penalty when
preferred lines are configured. Distances reported are always real distances.
"""
import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# 5 minutes per transfer at 1.5 minutes per km -> 3.33 km = 3333 m.
COMPREHENSIVE_TRANSFER_PENALTY_M = 3333
# Lexicographic weight so that one transfer outweighs any realistic distance.
LEAST_TRANSFER_WEIGHT_M = 10 ** 9
# Penalty added per edge that is not on a preferred line.
NON_PREFERRED_LINE_PENALTY_M = 200


class PathfindingConfig:
    """Settings for a path query.

    Attributes:
        mode: one of MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Minimum priority queue implemented on a binary heap.

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def size(self):
        """Number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based path computation from a source station.

    Attributes:
        source: source station number.
        config: the PathfindingConfig in use.
        dist_to: dict mapping reachable station number -> real distance (meters).
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station: {source!r}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to = {}
        # State-indexed data; a state is (station number, arriving line or None).
        self._cost = {}
        self._dist = {}
        self._transfers = {}
        self._pref = {}
        self._edge_to = {}
        # station number -> best state reaching it.
        self._best = {}

        self._run()
        self._select_best_states()

    # ----- cost helpers ---------------------------------------------------
    def _transfer_term(self, transfers):
        """Cost contribution of the transfer count, depending on the mode."""
        if self.config.mode == MODE_LEAST_TRANSFER:
            return transfers * LEAST_TRANSFER_WEIGHT_M
        if self.config.mode == MODE_COMPREHENSIVE:
            return transfers * COMPREHENSIVE_TRANSFER_PENALTY_M
        return 0

    def _preference_penalty(self, line):
        """Penalty for using a line that is not preferred."""
        if not self.config.preferred_lines:
            return 0
        return 0 if line in self.config.preferred_lines else NON_PREFERRED_LINE_PENALTY_M

    # ----- core algorithm -------------------------------------------------
    def _run(self):
        """Run Dijkstra's algorithm over (station, line) states."""
        start = (self.source, None)
        self._cost[start] = 0
        self._dist[start] = 0
        self._transfers[start] = 0
        self._pref[start] = 0

        pq = MinPQ()
        pq.insert(0, start)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            station, arrival_line = state
            base_dist = self._dist[state]
            base_transfers = self._transfers[state]
            base_pref = self._pref[state]

            for edge in self.graph.adj(station):
                if arrival_line is not None and edge.line != arrival_line:
                    transfers = base_transfers + 1
                else:
                    transfers = base_transfers
                if max_transfers is not None and transfers > max_transfers:
                    continue

                new_dist = base_dist + edge.distance
                new_pref = base_pref + self._preference_penalty(edge.line)
                new_cost = new_dist + self._transfer_term(transfers) + new_pref
                next_state = (edge.dest, edge.line)

                if next_state not in self._cost or new_cost < self._cost[next_state]:
                    self._cost[next_state] = new_cost
                    self._dist[next_state] = new_dist
                    self._transfers[next_state] = transfers
                    self._pref[next_state] = new_pref
                    self._edge_to[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

    def _select_best_states(self):
        """Pick, for each reachable station, the state with the lowest cost."""
        for state, cost in self._cost.items():
            station = state[0]
            if station not in self._best or cost < self._cost[self._best[station]]:
                self._best[station] = state
        self.dist_to = {station: self._dist[state] for station, state in self._best.items()}

    # ----- queries --------------------------------------------------------
    def has_path_to(self, target):
        """Return True if target is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target):
        """Return (stations, edges) for the best path from source to target.

        stations is ordered from source to target and includes both ends;
        edges has one fewer element. Returns ([], []) if unreachable.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        stations = []
        edges = []
        while True:
            stations.append(state[0])
            if state not in self._edge_to:
                break
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Number of line transfers on the best path to target (0 if unreachable)."""
        if target not in self._best:
            return 0
        return self._transfers[self._best[target]]
