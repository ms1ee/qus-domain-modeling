"""Path calculation: priority queue, path configuration and Dijkstra search.

The search runs over states (station, arriving line). Changing lines at a
station counts as a transfer, which allows correct handling of multi-line
interchange stations. Three query modes are supported:

- shortest_distance: minimise total distance (meters).
- least_transfer: minimise the number of transfers, then distance.
- comprehensive: minimise a composite score of distance plus a penalty per
  transfer.

Line preferences add a penalty to edges that are not on a preferred line.

Subway connections are traversable in both directions (the network is an
undirected weighted graph, PRD 3.2). If a connection is listed only in one
direction, a reversed copy is used for travel in the other direction.
"""

import heapq
import itertools

from models import Edge

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score penalty per transfer, in meters of equivalent distance.
TRANSFER_PENALTY_METERS = 1500.0
# Penalty per edge that is not on a preferred line, in meters.
PREFERENCE_PENALTY_METERS = 800.0


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are returned in insertion order; items themselves
    never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


def _build_travel_adjacency(graph):
    """Build the adjacency lists used for travel.

    Every listed connection is traversable in its listed direction. If the
    reverse connection (same line) is not listed, a reversed copy is added so
    the connection can also be travelled in the opposite direction.

    Returns:
        dict: station number -> list[Edge] of traversable edges.
    """
    edges = list(graph.edges())
    listed = {(e.source, e.dest, e.line) for e in edges}
    adj = {vertex: [] for vertex in graph.vertices()}
    added = set()

    for edge in edges:
        key = (edge.source, edge.dest, edge.line)
        if key in added:
            continue
        added.add(key)
        adj.setdefault(edge.source, []).append(edge)
        adj.setdefault(edge.dest, [])

        reverse_key = (edge.dest, edge.source, edge.line)
        if reverse_key not in listed and reverse_key not in added:
            added.add(reverse_key)
            adj.setdefault(edge.dest, []).append(
                Edge(edge.dest, edge.source, edge.weight, edge.line))
            adj.setdefault(edge.source, [])
    return adj


class ShortestPath:
    """Dijkstra-based optimal path search from a single source station.

    Attributes:
        source: Source station number.
        config: The PathfindingConfig used.
        dist_to: dict station number -> real travel distance (meters) of the
            selected path to that station.
    """

    def __init__(self, graph, source, config=None):
        self._adj = _build_travel_adjacency(graph)
        if source not in self._adj:
            raise ValueError(f"Unknown source station number: {source}")
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}

        self._start = (source, None)
        self._cost = {}      # state -> cost tuple (used for ordering)
        self._eff = {}       # state -> distance including preference penalties
        self._dist = {}      # state -> real distance (meters)
        self._trans = {}     # state -> number of transfers so far
        self._edge_to = {}   # state -> (previous state, Edge)
        self._best_state = {}          # station number -> best state reaching it
        self._transfer_by_vertex = {}  # station number -> transfer count

        self._run()

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def _make_cost(self, eff, trans):
        """Build the ordering key for a state according to the query mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (eff,)
        if mode == MODE_LEAST_TRANSFER:
            return (trans, eff)
        # Comprehensive: composite score.
        return (eff + trans * TRANSFER_PENALTY_METERS,)

    def _run(self):
        """Execute Dijkstra's algorithm with a heap-based priority queue."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_cost = self._make_cost(0, 0)
        self._cost[self._start] = start_cost
        self._eff[self._start] = 0
        self._dist[self._start] = 0
        self._trans[self._start] = 0

        pq = MinPQ()
        pq.insert(start_cost, self._start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost != self._cost[state]:
                continue  # stale queue entry
            vertex, line = state

            for edge in self._adj.get(vertex, []):
                is_transfer = line is not None and edge.line != line
                trans = self._trans[state] + (1 if is_transfer else 0)
                if max_transfers is not None and trans > max_transfers:
                    continue

                penalty = PREFERENCE_PENALTY_METERS if preferred and edge.line not in preferred else 0.0
                eff = self._eff[state] + edge.weight + penalty
                next_state = (edge.dest, edge.line)
                new_cost = self._make_cost(eff, trans)

                if next_state in self._cost and new_cost >= self._cost[next_state]:
                    continue

                self._cost[next_state] = new_cost
                self._eff[next_state] = eff
                self._dist[next_state] = self._dist[state] + edge.weight
                self._trans[next_state] = trans
                self._edge_to[next_state] = (state, edge)
                pq.insert(new_cost, next_state)

        self._select_best_states()

    def _select_best_states(self):
        """For each reached station choose the best state and expose results."""
        for state, cost in self._cost.items():
            vertex = state[0]
            current = self._best_state.get(vertex)
            if current is None or cost < self._cost[current]:
                self._best_state[vertex] = state

        for vertex, state in self._best_state.items():
            self.dist_to[vertex] = self._dist[state]
            self._transfer_by_vertex[vertex] = self._trans[state]

    # ------------------------------------------------------------------
    # Query API
    # ------------------------------------------------------------------
    def has_path_to(self, target):
        """Return True if a path to target exists under the current settings."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to target.

        Returns:
            (list of station numbers from source to target, list of Edge objects
            in travel order). Returns ([], []) if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []

        state = self._best_state[target]
        vertices = []
        edges = []
        while state != self._start:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            vertices.append(state[0])
            state = previous
        vertices.append(self.source)
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the selected path to target.

        Returns 0 if the target is unreachable (check has_path_to first).
        """
        return self._transfer_by_vertex.get(target, 0)
