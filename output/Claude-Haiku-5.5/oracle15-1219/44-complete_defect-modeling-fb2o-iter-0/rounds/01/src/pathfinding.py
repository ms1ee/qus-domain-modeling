"""Shortest-path computation on the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (MinPQ).
The search state is (station number, line the train arrived on), which lets the
algorithm count line changes (transfers) exactly along each candidate path.
"""

import heapq

from models import Graph

# Query modes.
MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0
# Equivalent distance (meters) charged per edge on a non-preferred line.
PREFERENCE_PENALTY_METERS = 50.0


class NoPathError(Exception):
    """Raised when no path exists to the requested station."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of line changes allowed, or None for no limit.
        preferred_lines: List of line names that are preferred when routing.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'; choose one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue backed by a binary heap.

    Items with equal priority are returned in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = 0

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, self._counter, item))
        self._counter += 1

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        return heapq.heappop(self._heap)[2]

    def min(self):
        """Return the item with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("min from an empty priority queue")
        return self._heap[0][2]

    def is_empty(self):
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)


class _SearchState:
    """Bookkeeping for one (station, arriving line) search state."""

    __slots__ = ("dist", "transfers", "penalty", "prev", "edge")

    def __init__(self, dist, transfers, penalty, prev, edge):
        self.dist = dist              # real travelled distance in meters
        self.transfers = transfers    # number of line changes so far
        self.penalty = penalty        # accumulated preference penalty (search only)
        self.prev = prev              # predecessor state key
        self.edge = edge              # edge used to arrive in this state


class ShortestPath:
    """Single-source shortest paths on a subway Graph using Dijkstra's algorithm.

    Attributes:
        dist_to: dict mapping station number to the real distance (meters) of the
            best path found to it.
    """

    def __init__(self, graph, source, config=None):
        if not isinstance(graph, Graph):
            raise TypeError("graph must be a Graph instance")
        if source not in graph.adjacency:
            raise ValueError(f"Unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._best_state = {}   # station number -> best settled state key
        self._states = {}       # state key -> _SearchState
        self._search()

    # ------------------------------------------------------------ cost function
    def _priority(self, state):
        """Return the comparable priority of a search state under the configured mode."""
        total = state.dist + state.penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (state.transfers, total)
        if mode == MODE_COMPREHENSIVE:
            return (total + state.transfers * TRANSFER_PENALTY_METERS, state.dist)
        # MODE_SHORTEST_DISTANCE
        return (total, state.transfers)

    # ------------------------------------------------------------------- search
    def _search(self):
        """Run Dijkstra's algorithm from the source station."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start_key = (self.source, None)
        start_state = _SearchState(0.0, 0, 0.0, None, None)
        self._states[start_key] = start_state

        pq = MinPQ()
        pq.insert(self._priority(start_state), start_key)
        settled = set()

        while not pq.is_empty():
            key = pq.del_min()
            if key in settled:
                continue  # stale heap entry
            settled.add(key)

            node, line = key
            state = self._states[key]
            if node not in self._best_state:
                # First settled state of a station is its optimal one.
                self._best_state[node] = key
                self.dist_to[node] = state.dist

            for edge in self.graph.neighbors(node):
                transfers = state.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = state.penalty
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_METERS

                candidate = _SearchState(state.dist + edge.distance, transfers,
                                         penalty, key, edge)
                next_key = (edge.dest, edge.line)
                if next_key in settled:
                    continue

                existing = self._states.get(next_key)
                if existing is None or self._priority(candidate) < self._priority(existing):
                    self._states[next_key] = candidate
                    pq.insert(self._priority(candidate), next_key)

    # ------------------------------------------------------------------ queries
    def has_path_to(self, target):
        """Return True if the target station is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the path from the source to the target.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects traversed between them)

        Raises:
            NoPathError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise NoPathError(f"No path to station number {target}")
        key = self._best_state[target]
        stations = []
        edges = []
        while key is not None:
            node, _ = key
            stations.append(node)
            state = self._states[key]
            if state.edge is not None:
                edges.append(state.edge)
            key = state.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to the target.

        Raises:
            NoPathError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise NoPathError(f"No path to station number {target}")
        return self._states[self._best_state[target]].transfers
