"""Shortest path computation on the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (``MinPQ``).
The search runs over states ``(station_number, line_of_last_segment)`` so that
line changes (transfers) can be counted and constrained. Three path modes are
supported:

* ``shortest_distance``: minimise total distance in meters.
* ``least_transfer``: minimise the number of transfers, then the distance.
* ``comprehensive``: minimise distance plus penalties for transfers and for
  segments that are not on the preferred lines.
"""

import heapq
import itertools

MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalty (in equivalent meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0

# Penalty (in equivalent meters) added per segment not on a preferred line.
PREFERENCE_PENALTY_M = 500.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: List of line names that are preferred.
    """

    def __init__(self, mode="comprehensive", max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Min priority queue implemented on top of ``heapq``.

    Items are stored with a monotonically increasing counter so that equal
    keys never require comparing the items themselves.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key."""
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self):
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Single-source shortest paths using Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping of reachable station number to the total distance in
            meters of the path chosen for that station.
    """

    def __init__(self, graph, source, config=None):
        if source not in graph:
            raise ValueError(f"Source vertex {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to = {}
        self._transfers = {}
        self._labels = {}   # state -> (key, distance, transfers, score)
        self._pred = {}     # state -> (previous_state, edge) or None for the source
        self._best = {}     # station number -> best state reaching it
        self._run()

    def _key(self, distance, transfers, score):
        """Build the priority tuple for the configured mode."""
        mode = self.config.mode
        if mode == "shortest_distance":
            return (distance, transfers)
        if mode == "least_transfer":
            return (transfers, distance)
        return (score, distance)

    def _run(self):
        """Run Dijkstra over (station, last_line) states."""
        start = (self.source, None)
        self._labels[start] = (self._key(0, 0, 0.0), 0, 0, 0.0)
        self._pred[start] = None

        pq = MinPQ()
        pq.insert(self._labels[start][0], start)

        settled = set()
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, last_line = state
            _, distance, transfers, score = self._labels[state]

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                added = 1 if (last_line is not None and edge.line != last_line) else 0
                new_transfers = transfers + added
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_distance = distance + edge.distance
                new_score = score + edge.distance + added * TRANSFER_PENALTY_M
                if preferred and edge.line not in preferred:
                    new_score += PREFERENCE_PENALTY_M

                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue
                candidate = self._key(new_distance, new_transfers, new_score)
                current = self._labels.get(next_state)
                if current is not None and current[0] <= candidate:
                    continue

                self._labels[next_state] = (candidate, new_distance, new_transfers, new_score)
                self._pred[next_state] = (state, edge)
                pq.insert(candidate, next_state)

        # Select the best state for every reachable station.
        best = {}
        for state, label in self._labels.items():
            node = state[0]
            if node not in best or label[0] < self._labels[best[node]][0]:
                best[node] = state
        best[self.source] = (self.source, None)

        for node, state in best.items():
            _, distance, transfers, _ = self._labels[state]
            self._best[node] = state
            self.dist_to[node] = distance
            self._transfers[node] = transfers

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._best

    def path_with_edges(self, target):
        """Return the path to ``target`` as ``(station_numbers, edges)``.

        ``station_numbers`` runs from the source to the target. ``edges`` holds
        the segments between consecutive stations (one fewer than the stations).
        Returns ``([], [])`` if the target is unreachable.
        """
        if target not in self._best:
            return [], []

        nodes = []
        edges = []
        state = self._best[target]
        while True:
            nodes.append(state[0])
            pred = self._pred[state]
            if pred is None:
                break
            prev_state, edge = pred
            edges.append(edge)
            state = prev_state

        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the chosen path to ``target``.

        Returns -1 if the target is unreachable.
        """
        return self._transfers.get(target, -1)
