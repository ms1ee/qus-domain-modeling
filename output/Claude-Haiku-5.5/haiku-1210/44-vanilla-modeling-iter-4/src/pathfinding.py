"""Shortest-path computation using Dijkstra's algorithm with a binary-heap priority queue.

The search runs over states ``(station_number, line_of_last_edge)`` so that
line changes (transfers) can be counted and constrained. Three query modes
are supported:

* ``shortest_distance``: minimize total travelled distance.
* ``least_transfer``: minimize number of transfers, then distance.
* ``comprehensive``: minimize a composite score
  (estimated minutes = 1.5 min/km + 5 min per transfer).

A line preference, when set, adds a penalty to edges on non-preferred lines.
"""

import heapq
import itertools

from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost (meters-equivalent) added for each edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_M = 1000.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (empty means no preference).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{mode}'")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue backed by ``heapq`` (binary heap).

    Items with equal priority are returned in insertion order. Priorities may
    be any mutually comparable values, including tuples.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def push(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def pop(self):
        """Remove and return ``(priority, item)`` with the smallest priority.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("pop from empty MinPQ")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def peek(self):
        """Return ``(priority, item)`` with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("peek from empty MinPQ")
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    @property
    def size(self):
        """Number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class _Label:
    """Best known label for a search state."""

    __slots__ = ("key", "dist", "cost_m", "transfers", "prev", "edge")

    def __init__(self, key, dist, cost_m, transfers, prev, edge):
        self.key = key              # comparable priority under the active mode
        self.dist = dist            # real travelled distance (meters)
        self.cost_m = cost_m        # distance plus line-preference penalties
        self.transfers = transfers  # number of line changes so far
        self.prev = prev            # previous state, or None for the source
        self.edge = edge            # edge used to reach this state


class ShortestPath:
    """Dijkstra shortest path from a source station.

    Attributes:
        algorithm: Name of the algorithm ("Dijkstra").
        mode: Active path query mode.
        dist_to: Mapping from station number to the travelled distance (meters)
            of the chosen path to that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.algorithm = "Dijkstra"
        self.mode = self.config.mode
        self.dist_to = {}
        self._labels = {}
        self._best_state = {}
        self._run()

    def _key(self, cost_m, transfers):
        """Build the priority tuple for a label under the active mode."""
        if self.mode == MODE_SHORTEST_DISTANCE:
            return (cost_m,)
        if self.mode == MODE_LEAST_TRANSFER:
            return (transfers, cost_m)
        return (cost_m / 1000.0 * MINUTES_PER_KM + transfers * MINUTES_PER_TRANSFER,)

    def _run(self):
        """Execute Dijkstra over (station, line) states."""
        start = (self.source, None)
        start_label = _Label(self._key(0.0, 0), 0.0, 0.0, 0, None, None)
        self._labels[start] = start_label

        pq = MinPQ()
        pq.push(start_label.key, start)
        settled = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            key, state = pq.pop()
            if state in settled:
                continue
            label = self._labels[state]
            if label.key != key:
                continue  # stale queue entry
            settled.add(state)

            node, line = state
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = label.dist

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                transfers = label.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                penalty = 0.0
                if preferred and edge.line not in preferred:
                    penalty = LINE_PREFERENCE_PENALTY_M

                cost_m = label.cost_m + edge.distance + penalty
                dist = label.dist + edge.distance
                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue

                new_key = self._key(cost_m, transfers)
                existing = self._labels.get(next_state)
                if existing is None or new_key < existing.key:
                    self._labels[next_state] = _Label(new_key, dist, cost_m, transfers, state, edge)
                    pq.push(new_key, next_state)

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path to ``target`` as ``(station_numbers, edges)``.

        ``station_numbers`` starts at the source and ends at ``target``;
        ``edges`` has one fewer element. Returns ``([], [])`` if unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        nodes = []
        edges = []
        state = self._best_state[target]
        while True:
            label = self._labels[state]
            nodes.append(state[0])
            if label.prev is None:
                break
            edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the chosen path to ``target`` (0 if unreachable)."""
        if not self.has_path_to(target):
            return 0
        return self._labels[self._best_state[target]].transfers

    def get_composite_score(self, target):
        """Return the composite score (estimated minutes) of the path to ``target``.

        Returns ``float('inf')`` if the target is unreachable.
        """
        if not self.has_path_to(target):
            return float("inf")
        label = self._labels[self._best_state[target]]
        return label.cost_m / 1000.0 * MINUTES_PER_KM + label.transfers * MINUTES_PER_TRANSFER
