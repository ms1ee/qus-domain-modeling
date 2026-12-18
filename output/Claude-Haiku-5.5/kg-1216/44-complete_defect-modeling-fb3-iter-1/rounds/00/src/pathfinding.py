"""Shortest-path computation: priority queue, path configuration, and Dijkstra search."""

import heapq
import itertools
from typing import NamedTuple

from models import Graph  # noqa: F401  (used for documentation of the graph type)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
SUPPORTED_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Upper bound on transfers used when the user does not set --max_transfers.
DEFAULT_TRANSFER_LIMIT = 10
# Equivalent distance (meters) charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Equivalent distance (meters) charged for each edge outside the preferred lines.
LINE_PENALTY_M = 200.0


class MinPQ:
    """Min priority queue backed by a binary heap (O(log n) insert and delete-min)."""

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, value):
        """Insert a value with a priority. Ties are broken by insertion order."""
        heapq.heappush(self._heap, (priority, next(self._counter), value))

    def del_min(self):
        """Remove and return (priority, value) with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, value = heapq.heappop(self._heap)
        return priority, value

    def min(self):
        """Return (priority, value) with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, value = self._heap[0]
        return priority, value

    def is_empty(self):
        return not self._heap

    def size(self):
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Settings that control how a route is searched.

    mode: one of shortest_distance, least_transfer, comprehensive.
    max_transfers: maximum number of line changes allowed (None = no explicit limit).
    preferred_lines: lines favoured during the search (list of line names).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in SUPPORTED_MODES:
            raise ValueError(
                f"Unsupported mode '{mode}', expected one of: {', '.join(SUPPORTED_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    @property
    def transfer_limit(self):
        """Effective transfer limit used by the search."""
        if self.max_transfers is None:
            return DEFAULT_TRANSFER_LIMIT
        return self.max_transfers


class _Label(NamedTuple):
    """Best known information for a search state."""

    key: tuple
    distance: float
    transfers: int
    prev: object
    edge: object


class ShortestPath:
    """Dijkstra's algorithm over (station, arrival line, transfers) states.

    Tracking the arrival line lets the search count line changes exactly, which is
    needed for transfer limits and least-transfer routing. dist_to reports, for each
    reachable station, the physical distance in meters of the selected path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._labels = {}
        self._best_state = {}
        self._run()

    # ------------------------------------------------------------ core search
    def _increment(self, edge, is_transfer):
        """Cost increment (tuple of non-negative components) for traversing an edge."""
        distance = float(edge.weight)
        transfer = 1.0 if is_transfer else 0.0
        preferred = self.config.preferred_lines
        off_preference = 1.0 if preferred and edge.line not in preferred else 0.0
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfer, distance, off_preference)
        if mode == MODE_COMPREHENSIVE:
            return (
                distance + transfer * TRANSFER_PENALTY_M + off_preference * LINE_PENALTY_M,
                transfer,
                distance,
            )
        # shortest_distance
        return (distance, off_preference, transfer)

    def _run(self):
        limit = self.config.transfer_limit
        start = (self.source, None, 0)
        start_key = (0.0, 0.0, 0.0)
        self._labels[start] = _Label(start_key, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(start_key, start)
        while not pq.is_empty():
            key, state = pq.del_min()
            label = self._labels[state]
            if key > label.key:
                continue  # stale queue entry
            node, line, transfers = state
            for edge in self.graph.adjacent(node):
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if new_transfers > limit:
                    continue
                increment = self._increment(edge, is_transfer)
                new_key = tuple(a + b for a, b in zip(key, increment))
                new_state = (edge.dest, edge.line, new_transfers)
                existing = self._labels.get(new_state)
                if existing is None or new_key < existing.key:
                    self._labels[new_state] = _Label(
                        new_key,
                        label.distance + edge.weight,
                        new_transfers,
                        state,
                        edge,
                    )
                    pq.insert(new_key, new_state)

        # Choose the best state for every reachable station.
        for state, label in self._labels.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or label.key < self._labels[best].key:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._labels[state].distance

    # ----------------------------------------------------------- query methods
    def has_path_to(self, target):
        """Return True if the target station is reachable within the constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return (station_numbers, edges) from the source to the target.

        Returns ([], []) if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = []
        edges = []
        while state is not None:
            label = self._labels[state]
            nodes.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the selected path to the target."""
        if target not in self._best_state:
            raise ValueError(f"No path to station number {target}")
        return self._labels[self._best_state[target]].transfers
