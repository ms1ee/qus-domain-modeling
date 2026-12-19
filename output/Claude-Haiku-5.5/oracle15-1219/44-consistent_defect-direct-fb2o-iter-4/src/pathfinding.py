"""Shortest path computation for the subway graph.

Dijkstra's algorithm runs over states ``(station_number, arrival_line)``.
This lets the algorithm count line changes (transfers) exactly, which is
needed for the minimum-transfer and comprehensive modes.

Modes:
    shortest_distance: minimise total distance (meters).
    least_transfer:    minimise transfers, then distance.
    comprehensive:     minimise distance + TRANSFER_PENALTY_METERS * transfers.

Line preferences add ``PREFERENCE_PENALTY_METERS`` to the cost of every
edge that is not on a preferred line. Physical distance is always reported
unchanged.
"""

import heapq
import itertools

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Composite score: roughly 5 minutes of travel expressed in meters
# (5 min at 1.5 min/km is about 3.3 km).
TRANSFER_PENALTY_METERS = 3000.0
PREFERENCE_PENALTY_METERS = 500.0


class MinPQ:
    """Min priority queue backed by a binary heap (``heapq``).

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given comparable key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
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
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'; expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def make_cost(self, effective_distance, transfers):
        """Return the comparable cost tuple for a partial path."""
        if self.mode == "shortest_distance":
            return (effective_distance,)
        if self.mode == "least_transfer":
            return (transfers, effective_distance)
        return (effective_distance + TRANSFER_PENALTY_METERS * transfers,)


class ShortestPath:
    """Single-source shortest paths using Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping station number -> physical distance (meters) of
            the chosen path from the source.
        cost_to: Mapping station number -> cost of the chosen path under
            the configured mode.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source vertex {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.cost_to = {}
        # state -> (cost, effective_distance, distance, transfers, prev_state, edge)
        self._info = {}
        # station number -> best state reaching it
        self._best_state = {}
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        cfg = self.config
        prefs = set(cfg.preferred_lines)
        start = (self.source, None)
        start_cost = cfg.make_cost(0.0, 0)
        self._info[start] = (start_cost, 0.0, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(start_cost, start)
        done = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            node, line = state
            cost, eff, dist, trans, _, _ = self._info[state]

            # The first state popped for a node is its optimal state.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = dist
                self.cost_to[node] = cost

            for edge in self.graph.adj(node):
                new_trans = trans + (1 if line is not None and edge.line != line else 0)
                if cfg.max_transfers is not None and new_trans > cfg.max_transfers:
                    continue
                penalty = PREFERENCE_PENALTY_METERS if (prefs and edge.line not in prefs) else 0.0
                new_eff = eff + edge.distance + penalty
                new_state = (edge.dest, edge.line)
                if new_state in done:
                    continue
                new_cost = cfg.make_cost(new_eff, new_trans)
                old = self._info.get(new_state)
                if old is None or new_cost < old[0]:
                    self._info[new_state] = (new_cost, new_eff, dist + edge.distance,
                                             new_trans, state, edge)
                    pq.insert(new_cost, new_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to ``target``.

        The path is built by backtracking from the target and then reversed.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` lists station
            numbers from the source to the target, and ``edges`` lists the
            traversed edges in the same travel order. Returns ``([], [])``
            if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        stations = []
        edges = []
        state = self._best_state[target]
        while True:
            node, _ = state
            stations.append(node)
            prev = self._info[state][4]
            edge = self._info[state][5]
            if prev is None:
                break
            edges.append(edge)
            state = prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the path to ``target``."""
        if target not in self._best_state:
            return 0
        return self._info[self._best_state[target]][3]
