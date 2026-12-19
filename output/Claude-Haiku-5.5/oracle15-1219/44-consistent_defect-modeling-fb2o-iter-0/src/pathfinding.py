"""
Path calculation for the Beijing Subway network.

Implements Dijkstra's shortest path algorithm on the subway graph with a
binary-heap priority queue (``MinPQ``). Because transfer counting and line
preferences depend on the line used to arrive at a station, the search runs
over states ``(station_number, arriving_line)``. The best state of every
station is then used to reconstruct the complete path.

Query modes:
    shortest_distance: minimise total distance in meters (plus line-preference
                       penalties when preferred lines are configured).
    least_transfer:    minimise the number of transfers, then distance.
    comprehensive:     minimise a composite score of distance plus a fixed
                       penalty per transfer.
"""

from __future__ import annotations

import heapq
import itertools

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score weights (in meters-equivalent).
TRANSFER_PENALTY_METERS = 1500
NON_PREFERRED_LINE_PENALTY_METERS = 300


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Line names that are preferred when routing.
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored as ``(key, value)`` pairs. A monotonically increasing
    counter breaks ties so that values never need to be comparable.
    """

    def __init__(self) -> None:
        self._heap: list = []
        self._counter = itertools.count()

    def insert(self, key, value) -> None:
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self):
        """Remove and return the ``(key, value)`` pair with the smallest key."""
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True when the queue holds no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._heap)


class _Label:
    """Best known information about reaching a search state."""

    __slots__ = ("cost", "dist", "transfers", "pref", "prev", "edge")

    def __init__(self, cost, dist, transfers, pref, prev, edge) -> None:
        self.cost = cost
        self.dist = dist
        self.transfers = transfers
        self.pref = pref
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source optimal path computation using Dijkstra's algorithm.

    Args:
        graph: The subway ``Graph``.
        source: Station number of the starting station.
        config: Optional ``PathfindingConfig``; defaults to shortest distance.

    Attributes:
        dist_to: Mapping from station number to the real travelled distance
            (meters) of the chosen path to that station. Only reachable
            stations are included.
    """

    def __init__(self, graph: Graph, source: str, config: PathfindingConfig = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[str, int] = {}
        self._labels: dict = {}
        self._best_state: dict = {}
        self._preferred = {line.strip().lower() for line in self.config.preferred_lines}
        self._run()

    def _cost(self, dist: int, transfers: int, pref: int):
        """Return the comparable cost tuple of a label for the current mode.

        ``pref`` is the accumulated line-preference penalty (meters-equivalent).
        """
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (dist + pref, 0)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, dist + pref)
        return (dist + pref + TRANSFER_PENALTY_METERS * transfers, dist)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        start_state = (self.source, None)
        start_label = _Label(self._cost(0, 0, 0), 0, 0, 0, None, None)
        self._labels[start_state] = start_label

        pq = MinPQ()
        pq.insert(start_label.cost, start_state)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, arriving_line = state

            for edge in self.graph.adjacent(node):
                transfers = label.transfers
                if arriving_line is not None and arriving_line != edge.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                pref = label.pref
                if self._preferred and edge.line.strip().lower() not in self._preferred:
                    pref += NON_PREFERRED_LINE_PENALTY_METERS

                dist = label.dist + edge.distance
                new_state = (edge.dest, edge.line)
                if new_state in settled:
                    continue
                new_cost = self._cost(dist, transfers, pref)
                existing = self._labels.get(new_state)
                if existing is None or new_cost < existing.cost:
                    self._labels[new_state] = _Label(new_cost, dist, transfers, pref, state, edge)
                    pq.insert(new_cost, new_state)

        # Select the best state for every reachable station.
        for state, label in self._labels.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or label.cost < self._labels[current].cost:
                self._best_state[node] = state
                self.dist_to[node] = label.dist

    def has_path_to(self, target: str) -> bool:
        """Return True if the target station is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target: str):
        """Reconstruct the optimal path to a target station.

        Returns:
            ``(stations, edges)`` where ``stations`` is the list of station
            numbers from source to target (inclusive) and ``edges`` is the list
            of traversed ``Edge`` objects. ``([], [])`` if unreachable.
        """
        if target not in self._best_state:
            return [], []
        label = self._labels[self._best_state[target]]
        edges: list[Edge] = []
        while label.prev is not None:
            edges.append(label.edge)
            label = self._labels[label.prev]
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of transfers on the optimal path to the target."""
        if target not in self._best_state:
            return 0
        return self._labels[self._best_state[target]].transfers


def find_shortest_distance_path(graph: Graph, source: str, target: str, max_transfers=None, preferred_lines=None) -> ShortestPath:
    """Compute the minimum-distance path search object for a source station."""
    config = PathfindingConfig(MODE_SHORTEST_DISTANCE, max_transfers, preferred_lines)
    return ShortestPath(graph, source, config)


def find_minimum_transfer_path(graph: Graph, source: str, target: str, max_transfers=None, preferred_lines=None) -> ShortestPath:
    """Compute the minimum-transfer path search object for a source station."""
    config = PathfindingConfig(MODE_LEAST_TRANSFER, max_transfers, preferred_lines)
    return ShortestPath(graph, source, config)


def find_comprehensive_path(graph: Graph, source: str, target: str, max_transfers=None, preferred_lines=None) -> ShortestPath:
    """Compute the composite-optimal path search object for a source station."""
    config = PathfindingConfig(MODE_COMPREHENSIVE, max_transfers, preferred_lines)
    return ShortestPath(graph, source, config)
