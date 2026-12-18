"""Shortest path computation with Dijkstra's algorithm over the subway graph.

The search runs on states of the form (station number, line of the last
segment travelled). This makes transfer counting exact: a transfer is counted
whenever the line used to enter a station differs from the line used to leave
it. The state-based search also supports the maximum transfer limit and the
soft line preference.

Optimization: a binary heap (MinPQ) gives O((V+E) log V) running time.
"""

import heapq
import itertools

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Soft penalty (in equivalent meters) added for every edge not on a preferred line.
PREFERENCE_PENALTY_METERS = 300.0
# Equivalent-distance penalty per transfer used by the comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (soft preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError("unknown query mode: %r" % (mode,))
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are served in insertion order (a sequence counter
    breaks ties and prevents comparisons of the payload objects).
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def delete_min(self):
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based optimal path computation from one source station.

    Attributes:
        source: Station number of the source.
        config: PathfindingConfig used for the computation.
        dist_to: dict mapping reachable station number -> travelled distance (meters)
            of the optimal path found to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError("source station %r is not part of the graph" % (source,))
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._transfers = {}
        self._best_state = {}   # station number -> best settled state
        self._info = {}         # state -> (cost, distance, transfers, preference penalty)
        self._parent = {}       # state -> (previous state, edge) or None for the start
        self._run()

    # ------------------------------------------------------------------
    # Cost model
    # ------------------------------------------------------------------
    def _is_preferred(self, line):
        """Return True if the line is preferred (or no preference is set)."""
        preferred = self.config.preferred_lines
        return not preferred or line in preferred

    def _cost(self, distance, transfers, preference_penalty):
        """Build the lexicographic priority key for a state according to the mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance + preference_penalty, transfers)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + preference_penalty)
        # MODE_COMPREHENSIVE
        return (distance + preference_penalty + TRANSFER_PENALTY_METERS * transfers, transfers)

    # ------------------------------------------------------------------
    # Dijkstra main loop
    # ------------------------------------------------------------------
    def _run(self):
        max_transfers = self.config.max_transfers
        start = (self.source, None)
        start_info = (self._cost(0.0, 0, 0.0), 0.0, 0, 0.0)
        self._info[start] = start_info
        self._parent[start] = None

        pq = MinPQ()
        pq.insert(start_info[0], start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.delete_min()
            if state in settled:
                continue
            settled.add(state)

            _, dist_s, transfers_s, pref_s = self._info[state]
            station, line = state

            # The first settled state of a station is its optimal state.
            if station not in self._best_state:
                self._best_state[station] = state
                self.dist_to[station] = dist_s
                self._transfers[station] = transfers_s

            for edge in self._graph.adj(station):
                new_transfers = transfers_s
                if line is not None and line != edge.line:
                    new_transfers += 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue

                new_dist = dist_s + edge.weight
                new_pref = pref_s
                if not self._is_preferred(edge.line):
                    new_pref += PREFERENCE_PENALTY_METERS
                new_cost = self._cost(new_dist, new_transfers, new_pref)

                old = self._info.get(new_state)
                if old is None or new_cost < old[0]:
                    self._info[new_state] = (new_cost, new_dist, new_transfers, new_pref)
                    self._parent[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if the target station is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the optimal path from the source to the target.

        Returns:
            tuple: (list of station numbers from source to target, list of Edge
            objects traversed in order). Both are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []

        state = self._best_state[target]
        states = []
        edges = []
        while True:
            states.append(state)
            parent = self._parent[state]
            if parent is None:
                break
            previous, edge = parent
            edges.append(edge)
            state = previous

        states.reverse()
        edges.reverse()
        stations = [s[0] for s in states]
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the optimal path to the target (0 if unreachable)."""
        return self._transfers.get(target, 0)
