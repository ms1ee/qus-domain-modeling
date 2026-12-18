"""Shortest-path computation over the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (MinPQ).
Path costs are tuples compared lexicographically, which lets the same search
serve three query modes:

* shortest_distance - minimise total distance (meters)
* least_transfer    - minimise number of line changes, then distance
* comprehensive     - distance plus a fixed penalty per transfer

Line preferences act as a tie-breaker: among otherwise equal paths, the one
using more preferred-line segments is chosen. The maximum transfer limit is a
hard constraint.

Because transfers depend on the line used to arrive at a station, the search
runs over states (station, arriving line[, transfer count]).
"""

import heapq
import itertools

SHORTEST_DISTANCE = "shortest_distance"
LEAST_TRANSFER = "least_transfer"
COMPREHENSIVE = "comprehensive"
VALID_MODES = (SHORTEST_DISTANCE, LEAST_TRANSFER, COMPREHENSIVE)

# Penalty, in meters-equivalent, added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode=SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}'")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min-priority queue implemented on top of a binary heap (heapq).

    Items are ordered by key; a monotonically increasing counter breaks ties so
    that items themselves never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    @property
    def size(self):
        """Number of items currently stored in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def del_min(self):
        """Remove and return a (key, item) pair with the smallest key."""
        key, _, item = heapq.heappop(self._heap)
        return key, item


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: dict station number -> distance in meters of the best path found.
        transfers_to: dict station number -> number of transfers on that best path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._state_key = {}    # state -> comparable cost key
        self._state_raw = {}    # state -> (distance, transfers, non-preferred edges)
        self._edge_to = {}      # state -> (previous state, Edge)
        self._best_state = {}   # station number -> best state reaching it
        self._run()
        self._finalize()

    # ------------------------------------------------------------------ helpers
    def _key(self, raw):
        """Convert raw accumulated costs into a lexicographically comparable key."""
        distance, transfers, nonpref = raw
        mode = self.config.mode
        if mode == LEAST_TRANSFER:
            return (transfers, distance, nonpref)
        if mode == COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_METERS * transfers, transfers, nonpref)
        return (distance, transfers, nonpref)

    # --------------------------------------------------------------- algorithm
    def _run(self):
        """Run Dijkstra's algorithm over (station, line[, transfers]) states."""
        max_transfers = self.config.max_transfers
        limited = max_transfers is not None
        preferred = set(self.config.preferred_lines)

        start = (self.source, None, 0)
        start_raw = (0.0, 0, 0)
        self._state_raw[start] = start_raw
        self._state_key[start] = self._key(start_raw)

        pq = MinPQ()
        pq.insert(self._state_key[start], start)

        while not pq.is_empty():
            key, state = pq.del_min()
            if key != self._state_key[state]:
                continue  # stale heap entry

            station, line, _ = state
            raw = self._state_raw[state]

            for neighbor, edge in self.graph.neighbors(station):
                transfer = 1 if (line is not None and edge.line != line) else 0
                new_transfers = raw[1] + transfer
                if limited and new_transfers > max_transfers:
                    continue

                nonpref = 1 if (preferred and edge.line not in preferred) else 0
                new_raw = (raw[0] + edge.weight, new_transfers, raw[2] + nonpref)
                new_state = (neighbor, edge.line, new_transfers if limited else 0)
                new_key = self._key(new_raw)

                old_key = self._state_key.get(new_state)
                if old_key is None or new_key < old_key:
                    self._state_key[new_state] = new_key
                    self._state_raw[new_state] = new_raw
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_key, new_state)

    def _finalize(self):
        """Select the best state for every station and fill the public results."""
        for state, key in self._state_key.items():
            station = state[0]
            best = self._best_state.get(station)
            if best is None or key < self._state_key[best]:
                self._best_state[station] = state

        for station, state in self._best_state.items():
            distance, transfers, _ = self._state_raw[state]
            self.dist_to[station] = distance
            self.transfers_to[station] = transfers

    # ----------------------------------------------------------------- queries
    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return (station numbers, edges) of the optimal path from source to target.

        Returns ([], []) if the target is unreachable. For source == target the
        result is ([source], []).
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []

        stations = []
        edges = []
        while True:
            stations.append(state[0])
            if state not in self._edge_to:
                break
            previous, edge = self._edge_to[state]
            edges.append(edge)
            state = previous

        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the optimal path to ``target`` (0 if unreachable)."""
        return self.transfers_to.get(target, 0)
