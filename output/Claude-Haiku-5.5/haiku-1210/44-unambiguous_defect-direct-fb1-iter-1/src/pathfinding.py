"""
Path calculation for the Beijing Subway.

Provides:
- MinPQ:              binary-heap priority queue used by Dijkstra's algorithm.
- PathfindingConfig:  query mode, transfer limit and line preferences.
- ShortestPath:       Dijkstra-based shortest path search.

Search is performed over states (station number, last line used). This lets the
algorithm count line changes (transfers) exactly and handle interchange stations
where several lines meet.

Query modes:
- shortest_distance: minimise total physical distance.
- least_transfer:    minimise number of transfers, then distance.
- comprehensive:     minimise distance plus a fixed penalty per transfer.

Line preference: segments on lines outside the preferred set receive an extra
cost (not counted in the reported distance), so preferred lines are favoured.
"""

import heapq
import itertools

from models import Edge  # noqa: F401  (re-exported for type reference)

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent extra distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1500.0
# Extra cost (meters) charged for each segment on a non-preferred line.
PREFERENCE_PENALTY_M = 800.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class MinPQ:
    """
    Min priority queue backed by a binary heap (heapq).

    Items with equal priority are served in insertion order, and items are
    never compared directly.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min(self):
        """Return ``(priority, item)`` with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def size(self):
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=MODE_COMPREHENSIVE, max_transfers=None, preferred_lines=None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.validate()

    def validate(self):
        """Raise ValueError if any setting is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown query mode '{self.mode}'; choose from {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if self.max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must contain only strings")

    def __repr__(self):
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class ShortestPath:
    """
    Dijkstra-based shortest path search from a source station.

    Attributes:
        dist_to: dict mapping reachable station number to the real distance (meters)
            of the chosen path from the source.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.config.validate()

        self._label = {}      # state -> (primary cost, secondary cost)
        self._real = {}       # state -> real distance in meters
        self._trans = {}      # state -> transfers used
        self._prev = {}       # state -> (previous state, edge)
        self._best = {}       # station number -> best state
        self.dist_to = {}
        self._run()

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        mode = self.config.mode
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = (self.source, None)
        self._label[start] = (0.0, 0.0)
        self._real[start] = 0
        self._trans[start] = 0

        pq = MinPQ()
        pq.insert((0.0, 0.0), start)
        settled = set()

        while not pq.is_empty():
            label, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            u, last_line = state
            dp, ds = label

            for edge in self.graph.adj(u):
                v = edge.other(u)
                transfer = 1 if (last_line is not None and last_line != edge.line) else 0
                new_transfers = self._trans[state] + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                next_state = (v, edge.line)
                if next_state in settled:
                    continue

                penalty = PREFERENCE_PENALTY_M if (preferred and edge.line not in preferred) else 0.0
                segment = edge.weight + penalty

                if mode == MODE_SHORTEST_DISTANCE:
                    new_label = (dp + segment, 0.0)
                elif mode == MODE_LEAST_TRANSFER:
                    new_label = (dp + transfer, ds + segment)
                else:  # MODE_COMPREHENSIVE
                    new_label = (dp + segment + TRANSFER_PENALTY_M * transfer, 0.0)

                old = self._label.get(next_state)
                if old is None or new_label < old:
                    self._label[next_state] = new_label
                    self._real[next_state] = self._real[state] + edge.weight
                    self._trans[next_state] = new_transfers
                    self._prev[next_state] = (state, edge)
                    pq.insert(new_label, next_state)

        # Select the best state for each station.
        for state, state_label in self._label.items():
            station = state[0]
            if station not in self._best or state_label < self._label[self._best[station]]:
                self._best[station] = state
        self._best[self.source] = start
        self.dist_to = {station: self._real[state] for station, state in self._best.items()}

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best

    def path_with_edges(self, target):
        """
        Return the path from the source to ``target``.

        Returns:
            tuple: (list of station numbers from source to target,
                    list of Edge objects along the path).

        Raises:
            PathNotFoundError: if the target is unreachable.
        """
        if target not in self._best:
            raise PathNotFoundError(f"no path to station {target} under the current constraints")
        start = (self.source, None)
        state = self._best[target]
        stations = []
        edges = []
        while state != start:
            stations.append(state[0])
            prev_state, edge = self._prev[state]
            edges.append(edge)
            state = prev_state
        stations.append(self.source)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """
        Return the number of line changes on the path to ``target``.

        Raises:
            PathNotFoundError: if the target is unreachable.
        """
        if target not in self._best:
            raise PathNotFoundError(f"no path to station {target} under the current constraints")
        return self._trans[self._best[target]]

    def get_distance(self, target):
        """Return the real distance (meters) of the path to ``target``."""
        if target not in self.dist_to:
            raise PathNotFoundError(f"no path to station {target} under the current constraints")
        return self.dist_to[target]
