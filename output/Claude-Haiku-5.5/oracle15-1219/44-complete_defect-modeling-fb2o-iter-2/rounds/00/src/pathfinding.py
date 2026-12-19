"""Path calculation: heap-based priority queue and Dijkstra shortest paths.

The search runs over states ``(station, line of last ride, transfers so far)``
so that line changes (transfers) can be counted and limited. Dijkstra's
algorithm with a binary-heap priority queue gives O((V+E) log V) behaviour
for the underlying graph (states are bounded by stations x lines x transfers).
"""

import heapq
import itertools
from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra ranking cost (not added to reported distance) per transfer in comprehensive mode.
TRANSFER_PENALTY_COMPREHENSIVE_M = 800.0
# Very large ranking cost per transfer so that least_transfer mode minimises transfers first.
TRANSFER_PENALTY_LEAST_TRANSFER_M = 1e9
# Ranking penalty for riding a line that is not the preferred one.
NON_PREFERRED_LINE_PENALTY_M = 500.0


class PathfindingConfig:
    """Configuration of a path search.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'; choose from {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal priority are returned in insertion order.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, object]] = []
        self._counter = itertools.count()

    def insert(self, priority: float, item: object) -> None:
        """Insert ``item`` with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self) -> object:
        """Remove and return the item with the smallest priority.

        Raises:
            IndexError: if the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        return heapq.heappop(self._heap)[2]

    def min_priority(self) -> float:
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class _SearchState:
    """Best known information about a search state."""

    __slots__ = ("cost", "distance", "transfers", "prev", "edge")

    def __init__(
        self,
        cost: float,
        distance: float,
        transfers: int,
        prev: Optional[tuple],
        edge: Optional[Edge],
    ) -> None:
        self.cost = cost            # ranking cost used by the priority queue
        self.distance = distance    # real accumulated distance in meters
        self.transfers = transfers  # number of line changes so far
        self.prev = prev            # predecessor state key
        self.edge = edge            # edge used to reach this state


StateKey = Tuple[int, Optional[str], int]


class ShortestPath:
    """Dijkstra-based path search from a source station.

    Args:
        graph: the weighted network graph.
        source: station number of the starting station.
        config: optional PathfindingConfig (defaults to shortest distance, no limits).

    Attributes:
        dist_to: station number -> real distance in meters of the chosen path.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._states: Dict[StateKey, _SearchState] = {}
        self._best_key: Dict[int, StateKey] = {}
        self._run()

    def _edge_increment(self, edge: Edge, transfer_happened: bool) -> float:
        """Ranking cost added when traversing ``edge``."""
        increment = edge.weight
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            increment += NON_PREFERRED_LINE_PENALTY_M
        if transfer_happened:
            if self.config.mode == MODE_LEAST_TRANSFER:
                increment += TRANSFER_PENALTY_LEAST_TRANSFER_M
            elif self.config.mode == MODE_COMPREHENSIVE:
                increment += TRANSFER_PENALTY_COMPREHENSIVE_M
        return increment

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the (station, line, transfers) state space."""
        start_key: StateKey = (self.source, None, 0)
        self._states[start_key] = _SearchState(0.0, 0.0, 0, None, None)

        queue = MinPQ()
        queue.insert(0.0, start_key)
        settled = set()
        max_transfers = self.config.max_transfers

        while not queue.is_empty():
            key = queue.del_min()
            if key in settled:
                continue  # stale heap entry
            settled.add(key)
            node, prev_line, transfers = key
            state = self._states[key]

            for edge in self.graph.adj(node):
                transfer_happened = prev_line is not None and edge.line != prev_line
                new_transfers = transfers + (1 if transfer_happened else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                next_key: StateKey = (edge.dest, edge.line, new_transfers)
                if next_key in settled:
                    continue
                new_cost = state.cost + self._edge_increment(edge, transfer_happened)
                existing = self._states.get(next_key)
                if existing is None or new_cost < existing.cost:
                    self._states[next_key] = _SearchState(
                        new_cost,
                        state.distance + edge.weight,
                        new_transfers,
                        key,
                        edge,
                    )
                    queue.insert(new_cost, next_key)

        # Choose the best state for every reachable station.
        for key, state in self._states.items():
            node = key[0]
            best = self._best_key.get(node)
            if best is None:
                self._best_key[node] = key
                continue
            best_state = self._states[best]
            if (state.cost, state.distance) < (best_state.cost, best_state.distance):
                self._best_key[node] = key

        for node, key in self._best_key.items():
            self.dist_to[node] = self._states[key].distance

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_key

    def _path_edges(self, target: int) -> List[Edge]:
        key = self._best_key[target]
        edges: List[Edge] = []
        while True:
            state = self._states[key]
            if state.prev is None:
                break
            edges.append(state.edge)
            key = state.prev
        edges.reverse()
        return edges

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the optimal path to ``target``.

        Returns ``([], [])`` if the target is unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        edges = self._path_edges(target)
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of line changes along the optimal path to ``target`` (0 if unreachable)."""
        if not self.has_path_to(target):
            return 0
        edges = self._path_edges(target)
        count = 0
        for previous, current in zip(edges, edges[1:]):
            if previous.line != current.line:
                count += 1
        return count
