"""
Shortest path computation on the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (``MinPQ``),
giving O((V+E) log V) complexity for each query. The search runs over states
``(station, line)`` so that line changes (transfers) can be counted and
penalised, which supports the three query modes and the transfer / line
preference options.
"""

import heapq
import itertools
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)
DEFAULT_MODE = MODE_COMPREHENSIVE

# In comprehensive mode each transfer is treated as this many meters of extra cost.
TRANSFER_PENALTY_M = 1000.0
# Soft penalty (meters) applied to each segment that is not on a preferred line.
NON_PREFERRED_LINE_PENALTY_M = 300.0


class PathNotFoundError(Exception):
    """Raised when no path exists between two stations under the current constraints."""


class MinPQ:
    """
    Min-priority queue implemented on top of the ``heapq`` binary heap.

    Items are stored as ``(key, counter, item)`` so that keys never need to be
    compared on the item itself and insertion order breaks ties.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._counter = itertools.count()

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, key: Any, item: Any) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min_key(self) -> Any:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][0]

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return the ``(key, item)`` pair with the smallest key."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item


@dataclass
class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of transfers allowed (None = unlimited).
        preferred_lines: Lines that are preferred; segments on other lines get
            a soft penalty. Empty list means no preference.
    """

    mode: str = DEFAULT_MODE
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)

    def validate(self) -> None:
        """
        Validate the configuration.

        Raises:
            ValueError: If the mode is unknown or max_transfers is negative.
        """
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None and self.max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")


@dataclass
class _Label:
    """Best-known accumulated values for a search state."""

    distance: float
    penalty: float
    transfers: int


State = Tuple[int, Optional[str]]


class ShortestPath:
    """
    Single-source shortest path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping from station number to the real travelled distance
            (meters) of the best path found to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        """
        Run the search from ``source``.

        Args:
            graph: The subway graph.
            source: Station number of the origin.
            config: Query configuration; defaults to ``PathfindingConfig()``.

        Raises:
            ValueError: If the configuration is invalid or the source is unknown.
        """
        self.algorithm = "Dijkstra (binary heap priority queue)"
        self.weight_unit = "meters"
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")

        self.dist_to: Dict[int, float] = {}
        self._labels: Dict[State, _Label] = {}
        self._edge_to: Dict[State, Tuple[State, Edge]] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    def _cost(self, label: _Label) -> Tuple[float, ...]:
        """Priority key of a label, depending on the query mode."""
        weighted = label.distance + label.penalty
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (weighted,)
        if mode == MODE_LEAST_TRANSFER:
            return (float(label.transfers), weighted)
        # comprehensive: distance plus a penalty per transfer
        return (weighted + TRANSFER_PENALTY_M * label.transfers,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, incoming line) states."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start: State = (self.source, None)
        start_label = _Label(0.0, 0.0, 0)
        self._labels[start] = start_label

        pq = MinPQ()
        pq.insert(self._cost(start_label), start)
        done = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            node, in_line = state
            label = self._labels[state]

            # The first time a station is settled is its optimal state.
            if node not in self._best_state:
                self._best_state[node] = state
                self.dist_to[node] = label.distance

            for edge in self.graph.adj.get(node, []):
                transfers = label.transfers
                if in_line is not None and edge.line != in_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                new_state: State = (edge.dest, edge.line)
                if new_state in done:
                    continue

                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += NON_PREFERRED_LINE_PENALTY_M

                new_label = _Label(label.distance + edge.distance, penalty, transfers)
                new_cost = self._cost(new_label)
                old = self._labels.get(new_state)
                if old is None or new_cost < self._cost(old):
                    self._labels[new_state] = new_label
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

    def has_path_to(self, target: int) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def _require_state(self, target: int) -> State:
        """Return the best state of the target or raise PathNotFoundError."""
        if target not in self._best_state:
            raise PathNotFoundError(f"No path from station {self.source} to station {target}")
        return self._best_state[target]

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """
        Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list
            of station numbers (source first, target last) and ``edges`` is the
            ordered list of traversed Edge objects (``len(stations) - 1`` items).

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        state = self._require_state(target)
        start: State = (self.source, None)
        nodes: List[int] = [target]
        edges: List[Edge] = []
        while state != start:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """
        Return the number of line transfers on the best path to ``target``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        state = self._require_state(target)
        return self._labels[state].transfers

    def get_distance(self, target: int) -> float:
        """Return the travelled distance in meters to ``target``."""
        if target not in self.dist_to:
            raise PathNotFoundError(f"No path from station {self.source} to station {target}")
        return self.dist_to[target]
