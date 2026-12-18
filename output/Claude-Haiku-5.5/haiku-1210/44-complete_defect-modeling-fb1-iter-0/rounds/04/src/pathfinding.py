"""Shortest-path computation using Dijkstra's algorithm with a binary heap.

The search runs over states (station, arriving line, transfers so far) so that
transfer limits, line preferences and multi-line interchange stations can be
handled correctly. Each state is expanded at most once.
"""

import math

try:
    from src.fare_calculator import calculate_estimated_time
    from src.models import LineSegment, Route, Transfer
except ImportError:  # modules imported directly from the src/ directory
    from fare_calculator import calculate_estimated_time
    from models import LineSegment, Route, Transfer

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Ranking-only penalty (meters-equivalent) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1500.0
# Ranking-only penalty (meters-equivalent) for each edge not on a preferred line.
# Large enough that any path using only preferred lines is chosen over one that
# uses non-preferred lines, while reported distances remain the real distances.
LINE_PREFERENCE_PENALTY_METERS = 1_000_000.0


class PathfindingConfig:
    """Configuration of a path query."""

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE, max_transfers=None,
                 preferred_lines=None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented as an explicit binary heap.

    Entries are (key, value) pairs; only keys are compared.
    """

    def __init__(self) -> None:
        self.heap: list = []

    @property
    def size(self) -> int:
        return len(self.heap)

    def is_empty(self) -> bool:
        return not self.heap

    def insert(self, key, value) -> None:
        """Insert a value with the given priority key."""
        self.heap.append((key, value))
        self._swim(len(self.heap) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self.heap:
            raise IndexError("MinPQ is empty")
        return self.heap[0][0]

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key."""
        if not self.heap:
            raise IndexError("MinPQ is empty")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sink(0)
        return top

    def _less(self, i: int, j: int) -> bool:
        return self.heap[i][0] < self.heap[j][0]

    def _swap(self, i: int, j: int) -> None:
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self.heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(child, k)
                k = child
            else:
                break


class _Label:
    """Best known label for one search state."""

    __slots__ = ("cost", "distance", "transfers", "penalty", "prev", "edge")

    def __init__(self, cost, distance, transfers, penalty, prev, edge) -> None:
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.penalty = penalty
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source shortest path computation over a subway Graph.

    ``dist_to`` maps every station number to its distance from the source;
    unreachable stations have distance ``math.inf``.
    """

    def __init__(self, graph, source: int, config=None) -> None:
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        # station number -> real travelled distance (meters); inf if unreachable
        self.dist_to: dict = {}
        # station number -> number of transfers on the chosen path
        self.transfers_to: dict = {}
        self._labels: dict = {}
        self._best_state: dict = {}
        self._run()

    def _transfer_limit(self) -> int:
        """Maximum transfers explored (user limit, or number of lines if unlimited)."""
        if self.config.max_transfers is not None:
            return self.config.max_transfers
        lines = {e.line for edges in self.graph.adjacency_list.values() for e in edges}
        return max(len(lines), 1)

    def _cost(self, distance: float, transfers: int, penalty: float) -> tuple:
        """Lexicographic ranking cost according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + penalty + transfers * TRANSFER_PENALTY_METERS, distance)
        return (distance + penalty, distance)

    def _run(self) -> None:
        # Every station starts unreachable (distance inf, 0 transfers).
        for station in self.graph.adjacency_list:
            self.dist_to[station] = math.inf
            self.transfers_to[station] = 0
        if self.source not in self.dist_to:
            self.dist_to[self.source] = math.inf
            self.transfers_to[self.source] = 0

        limit = self._transfer_limit()
        preferred = set(self.config.preferred_lines)

        start_state = (self.source, None, 0)
        start_label = _Label(self._cost(0.0, 0, 0.0), 0.0, 0, 0.0, None, None)
        labels = {start_state: start_label}

        queue = MinPQ()
        queue.insert(start_label.cost, start_state)
        finalized = set()

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in finalized:
                continue
            finalized.add(state)
            station, line, _ = state
            label = labels[state]

            for edge in self.graph.neighbors(station):
                if line is None or edge.line == line:
                    transfers = label.transfers
                else:
                    transfers = label.transfers + 1
                if transfers > limit:
                    continue
                next_state = (edge.dest, edge.line, transfers)
                if next_state in finalized:
                    continue
                distance = label.distance + edge.distance
                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += LINE_PREFERENCE_PENALTY_METERS
                cost = self._cost(distance, transfers, penalty)
                current = labels.get(next_state)
                if current is None or cost < current.cost:
                    labels[next_state] = _Label(cost, distance, transfers, penalty,
                                                state, edge)
                    queue.insert(cost, next_state)

        self._labels = labels
        # Choose the best state per station (deterministic: dict insertion order).
        for state, label in labels.items():
            station = state[0]
            best = self._best_state.get(station)
            if best is None or label.cost < labels[best].cost:
                self._best_state[station] = state
        for station, state in self._best_state.items():
            self.dist_to[station] = labels[state].distance
            self.transfers_to[station] = labels[state].transfers

    def has_path(self, target: int) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def get_transfer_count(self, target: int) -> int:
        """Return the number of transfers on the shortest path to target."""
        return self.transfers_to.get(target, 0)

    def path_with_edges(self, target: int) -> tuple:
        """Return (station numbers, edges) of the path from source to target.

        Both lists are empty if the target is unreachable. The station list
        starts with the source and ends with the target; the edge list has one
        element fewer than the station list.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        stations: list = []
        edges: list = []
        current = state
        while current is not None:
            label = self._labels[current]
            stations.append(current[0])
            if label.edge is not None:
                edges.append(label.edge)
            current = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges


def _unique(items) -> list:
    """Return items with duplicates removed, preserving order."""
    return list(dict.fromkeys(items))


def _build_segments(names: list, edges: list) -> list:
    """Group consecutive edges by line into LineSegment objects."""
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    current = [names[0]]
    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(LineSegment(current_line, current))
            current_line = edge.line
            current = [names[index]]
        current.append(names[index + 1])
    segments.append(LineSegment(current_line, current))
    return segments


def build_route(graph, shortest_path: ShortestPath, target: int):
    """Build a Route object from a computed ShortestPath.

    Returns None if the target is unreachable.
    """
    stations, edges = shortest_path.path_with_edges(target)
    if not stations:
        return None

    names = [graph.station_name(n) for n in stations]
    total_distance = sum(edge.distance for edge in edges)
    segments = _build_segments(names, edges)

    transfers = []
    for index in range(1, len(edges)):
        if edges[index].line != edges[index - 1].line:
            station_name = names[index]
            lines = graph.lines_of(station_name)
            if not lines:
                lines = _unique([edges[index - 1].line, edges[index].line])
            transfers.append(Transfer(station_name, lines))

    transfer_count = len(transfers)
    involved_lines = _unique(edge.line for edge in edges)
    return Route(
        station_sequence=names,
        total_distance=total_distance,
        transfer_count=transfer_count,
        estimated_time=calculate_estimated_time(total_distance, transfer_count),
        involved_lines=involved_lines,
        transfers=transfers,
        segments=segments,
    )
