"""Shortest-path search over the subway graph using Dijkstra's algorithm.

The search runs over labels of the form (station number, arriving line,
transfers so far). Tracking the line allows the search to detect line
changes (transfers), enforce a maximum transfer limit, and apply the cost
model of the selected query mode:

* ``shortest_distance``: cost = physical distance (meters).
* ``least_transfer``: cost is lexicographic (transfers, then distance).
* ``comprehensive``: cost = distance + a penalty per transfer.

``dist_to`` always holds the true shortest physical distance from the source
to every reachable station, independent of the query mode.

A binary-heap priority queue (:class:`MinPQ`) keeps the complexity at
O((V + E) log V) for the number of labels explored.
"""

import heapq
import itertools
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Hard limit on transfers explored when no explicit maximum is configured.
DEFAULT_TRANSFER_CAP = 10
# Distance-equivalent penalty (meters) for each transfer in comprehensive mode.
COMPREHENSIVE_TRANSFER_PENALTY_M = 2000.0
# Weight (meters) of one transfer in least-transfer mode; larger than any network distance.
LEAST_TRANSFER_WEIGHT_M = 10_000_000.0
# Extra cost (meters) for riding an edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 1000.0


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum number of line changes, or None for no explicit limit.
        preferred_lines: line names the passenger prefers; riding other lines is penalized.
    """

    def __init__(
        self,
        mode: str = MODE_COMPREHENSIVE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(
                f"Unsupported mode '{mode}'. Choose from: {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Min-priority queue implemented on top of a binary heap.

    Items with equal priority are returned in insertion order.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, object]] = []
        self._counter = itertools.count()

    def insert(self, priority: float, item) -> None:
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self) -> Tuple[float, object]:
        """Remove and return the (priority, item) pair with the smallest priority.

        Raises:
            IndexError: if the queue is empty.
        """
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min(self) -> Tuple[float, object]:
        """Return the smallest (priority, item) pair without removing it."""
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    @property
    def size(self) -> int:
        """Number of items in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


@dataclass
class _Label:
    """Best known information about one search state."""

    cost: float
    distance: float
    transfers: int
    prev: Optional[tuple]
    edge: Optional[Edge]


State = Tuple[int, Optional[str], int]


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        source: station number of the origin.
        config: the PathfindingConfig used for the search.
        dist_to: mapping station number -> shortest physical distance (meters)
            from the source; only reachable stations are included.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self._transfer_limit = (
            self.config.max_transfers
            if self.config.max_transfers is not None
            else DEFAULT_TRANSFER_CAP
        )
        self._labels: Dict[State, _Label] = {}
        self._best_state: Dict[int, State] = {}
        self.dist_to: Dict[int, float] = {}
        self._run()
        self.dist_to = self._shortest_distances()

    # ------------------------------------------------------------ search
    def _step_cost(self, edge: Edge, is_transfer: bool) -> float:
        """Return the cost of traversing one edge under the configured mode."""
        cost = float(edge.weight)
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += PREFERENCE_PENALTY_M
        if is_transfer:
            if self.config.mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT_M
            elif self.config.mode == MODE_COMPREHENSIVE:
                cost += COMPREHENSIVE_TRANSFER_PENALTY_M
        return cost

    def _run(self) -> None:
        start: State = (self.source, None, 0)
        self._labels[start] = _Label(0.0, 0.0, 0, None, None)
        queue = MinPQ()
        queue.insert(0.0, start)

        while not queue.is_empty():
            cost, state = queue.del_min()
            label = self._labels[state]
            if cost > label.cost:
                continue  # stale queue entry
            node, line, transfers = state

            for edge in self.graph.neighbors(node):
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if new_transfers > self._transfer_limit:
                    continue
                new_cost = cost + self._step_cost(edge, is_transfer)
                new_state: State = (edge.dest, edge.line, new_transfers)
                existing = self._labels.get(new_state)
                if existing is None or new_cost < existing.cost:
                    self._labels[new_state] = _Label(
                        cost=new_cost,
                        distance=label.distance + edge.weight,
                        transfers=new_transfers,
                        prev=state,
                        edge=edge,
                    )
                    queue.insert(new_cost, new_state)

        for state, label in self._labels.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or label.cost < self._labels[best].cost:
                self._best_state[node] = state

    def _shortest_distances(self) -> Dict[int, float]:
        """Plain Dijkstra on physical distance, ignoring mode, transfers and preferences."""
        distances: Dict[int, float] = {self.source: 0.0}
        queue = MinPQ()
        queue.insert(0.0, self.source)
        while not queue.is_empty():
            current, node = queue.del_min()
            if current > distances.get(node, math.inf):
                continue
            for edge in self.graph.neighbors(node):
                candidate = current + edge.weight
                if candidate < distances.get(edge.dest, math.inf):
                    distances[edge.dest] = candidate
                    queue.insert(candidate, edge.dest)
        return distances

    # ------------------------------------------------------------ queries
    def has_path(self, target: int) -> bool:
        """Return True if the target station is reachable within the constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the optimal path from the source to the target.

        Returns:
            A tuple (station numbers from source to target, edges traversed in order).
            For source == target the edge list is empty.

        Raises:
            PathNotFoundError: if the target is unreachable under the constraints.
        """
        state = self._require_state(target)
        edges: List[Edge] = []
        current = state
        while True:
            label = self._labels[current]
            if label.prev is None:
                break
            edges.append(label.edge)
            current = label.prev
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the optimal path to the target."""
        return self._labels[self._require_state(target)].transfers

    def get_distance(self, target: int) -> float:
        """Return the physical distance (meters) of the optimal path to the target."""
        return self._labels[self._require_state(target)].distance

    def _require_state(self, target: int) -> State:
        state = self._best_state.get(target)
        if state is None:
            if self.config.max_transfers is not None:
                raise PathNotFoundError(
                    f"No route found within the transfer limit of {self.config.max_transfers}"
                )
            raise PathNotFoundError("No route found between the selected stations")
        return state
