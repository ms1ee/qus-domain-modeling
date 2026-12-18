"""
Path calculation for the Beijing Subway.

Implements Dijkstra's algorithm on a state graph whose states are
(station number, line of the last edge). This allows transfers (line changes)
to be counted and optimised. A binary-heap priority queue (MinPQ) drives the
search, giving O((V+E) log V) behaviour.

Path modes:
    shortest_distance : minimise travelled distance
    least_transfer    : minimise number of transfers, distance breaks ties
    comprehensive     : composite score of distance plus transfer penalty
"""

from typing import Dict, Hashable, List, Optional, Tuple

from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER
from models import Edge, Graph

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
DEFAULT_MODE = "shortest_distance"

# A transfer costs as much as walking this many meters (5 min at 1.5 min/km).
TRANSFER_PENALTY_METERS = MINUTES_PER_TRANSFER / MINUTES_PER_KM * 1000.0
# Dominant weight used by least_transfer mode so transfers outrank distance.
LEAST_TRANSFER_WEIGHT = 1e7
# Penalty per edge that runs on a non-preferred line (when preferences are set).
LINE_PREFERENCE_PENALTY_METERS = 1000.0


class MinPQ:
    """
    Min priority queue implemented as a binary heap.

    Items with equal keys are served in insertion order.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, object]] = []
        self._seq = 0

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, key: float, item) -> None:
        """Insert an item with the given priority key."""
        self._heap.append((key, self._seq, item))
        self._seq += 1
        self._sift_up(len(self._heap) - 1)

    def min_key(self) -> float:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self) -> Tuple[float, object]:
        """Remove and return (key, item) with the smallest key."""
        heap = self._heap
        if not heap:
            raise IndexError("priority queue is empty")
        top = heap[0]
        last = heap.pop()
        if heap:
            heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _sift_up(self, index: int) -> None:
        heap = self._heap
        while index > 0:
            parent = (index - 1) // 2
            if (heap[index][0], heap[index][1]) < (heap[parent][0], heap[parent][1]):
                heap[index], heap[parent] = heap[parent], heap[index]
                index = parent
            else:
                break

    def _sift_down(self, index: int) -> None:
        heap = self._heap
        size = len(heap)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < size and (heap[left][0], heap[left][1]) < (heap[smallest][0], heap[smallest][1]):
                smallest = left
            if right < size and (heap[right][0], heap[right][1]) < (heap[smallest][0], heap[smallest][1]):
                smallest = right
            if smallest == index:
                break
            heap[index], heap[smallest] = heap[smallest], heap[index]
            index = smallest


class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger (list of names).
    """

    def __init__(self, mode: str = DEFAULT_MODE, max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])
        self.validate()

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown path mode '{self.mode}', expected one of {VALID_MODES}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if self.max_transfers < 0:
                raise ValueError("max_transfers cannot be negative")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must contain only strings")


class _Label:
    """Best known labelling of a search state."""

    __slots__ = ("cost", "distance", "transfers", "previous", "edge")

    def __init__(self, cost: float, distance: float, transfers: int,
                 previous: Optional[Tuple[Hashable, Optional[str]]], edge: Optional[Edge]):
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.previous = previous
        self.edge = edge


class ShortestPath:
    """
    Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: Mapping station number -> best weighted cost to reach it
                 (in meters for shortest_distance mode).
    """

    def __init__(self, graph: Graph, source: Hashable, config: Optional[PathfindingConfig] = None):
        if not isinstance(graph, Graph):
            raise TypeError("graph must be a Graph instance")
        if not graph.has_node(source):
            raise ValueError(f"unknown source station number: {source!r}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        self.dist_to: Dict[Hashable, float] = {}
        self._labels: Dict[Tuple[Hashable, Optional[str]], _Label] = {}
        self._best_state: Dict[Hashable, Tuple[Hashable, Optional[str]]] = {}
        self._run()

    def _edge_cost(self, edge: Edge, is_transfer: bool) -> float:
        """Weighted cost of traversing ``edge`` under the configured mode."""
        cost = edge.weight
        mode = self.config.mode
        if is_transfer:
            if mode == "least_transfer":
                cost += LEAST_TRANSFER_WEIGHT
            elif mode == "comprehensive":
                cost += TRANSFER_PENALTY_METERS
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += LINE_PREFERENCE_PENALTY_METERS
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        start_state = (self.source, None)
        self._labels[start_state] = _Label(0.0, 0.0, 0, None, None)

        queue = MinPQ()
        queue.insert(0.0, start_state)
        settled = set()
        max_transfers = self.config.max_transfers

        while not queue.is_empty():
            cost, state = queue.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, current_line = state

            for edge in self._graph.adjacent(node):
                is_transfer = current_line is not None and edge.line != current_line
                transfers = label.transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_cost = label.cost + self._edge_cost(edge, is_transfer)
                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue
                existing = self._labels.get(next_state)
                if existing is None or new_cost < existing.cost:
                    self._labels[next_state] = _Label(
                        new_cost, label.distance + edge.weight, transfers, state, edge)
                    queue.insert(new_cost, next_state)

        for state, label in self._labels.items():
            node = state[0]
            if node not in self.dist_to or label.cost < self.dist_to[node]:
                self.dist_to[node] = label.cost
                self._best_state[node] = state

    def has_path_to(self, target: Hashable) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target: Hashable) -> Tuple[List[Hashable], List[Edge]]:
        """
        Reconstruct the path from the source to ``target``.

        Returns:
            (stations, edges): station numbers from source to target and the
            edges traversed between them. ``([], [])`` if unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        edges: List[Edge] = []
        while True:
            label = self._labels[state]
            if label.previous is None:
                break
            edges.append(label.edge)
            state = label.previous
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target: Hashable) -> int:
        """Number of line changes on the best path to ``target`` (0 if unreachable)."""
        if target not in self._best_state:
            return 0
        return self._labels[self._best_state[target]].transfers

    def distance_to_meters(self, target: Hashable) -> float:
        """Actual travelled distance in meters on the best path (0.0 if unreachable)."""
        if target not in self._best_state:
            return 0.0
        return self._labels[self._best_state[target]].distance
