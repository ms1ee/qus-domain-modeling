"""Path calculation for the Beijing Subway network.

Implements:
    * ``MinPQ``: a binary-heap priority queue (O(log n) insert / delete-min).
    * ``PathfindingConfig``: query options (mode, transfer limit, line preference).
    * ``ShortestPath``: Dijkstra's algorithm with path backtracking.

The search runs over states ``(station number, line used to arrive)`` so that
line changes (transfers) can be counted, limited and optimised. Each state is
relaxed at most once, giving O((V+E) log V) behaviour over the expanded
state space.
"""

import heapq
import itertools
from typing import Any, Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 500.0
# Extra cost (meters) charged for riding a line outside the preferred lines.
PREFERENCE_PENALTY_M = 1000.0

State = Tuple[str, Optional[str]]


class NoPathError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal priority are served in insertion order, and items are
    never compared directly (a sequence number breaks ties).
    """

    def __init__(self):
        self._heap: List[Tuple[Any, int, Any]] = []
        self._counter = itertools.count()

    def insert(self, priority: Any, item: Any) -> None:
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min(self) -> Tuple[Any, Any]:
        """Return ``(priority, item)`` with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class PathfindingConfig:
    """Options controlling a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers; riding other lines is penalised.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []


class _Label:
    """Best-known cost information for a search state."""

    __slots__ = ("dist", "transfers", "penalty", "key", "parent", "edge")

    def __init__(self, dist, transfers, penalty, key, parent, edge):
        self.dist = dist
        self.transfers = transfers
        self.penalty = penalty
        self.key = key
        self.parent = parent
        self.edge = edge


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Args:
        graph: The weighted station graph.
        source: Station number of the starting station.
        config: Query options; defaults to ``PathfindingConfig()``.

    Attributes:
        dist_to: Actual travelled distance (meters) to each reachable station
            along the optimal path chosen for that station.
    """

    def __init__(self, graph: Graph, source: str, config: Optional[PathfindingConfig] = None):
        if not graph.has_node(source):
            raise ValueError(f"Source station {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[str, float] = {}
        self._labels: Dict[State, _Label] = {}
        self._best_state: Dict[str, State] = {}
        self._search()

    def _key(self, dist: float, penalty: float, transfers: int) -> Tuple[float, ...]:
        """Compute the priority key of a state according to the query mode.

        All keys are lexicographic sums of non-negative components, so the
        Dijkstra invariant (costs never decrease along a path) holds.
        """
        total = dist + penalty
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, total)
        if mode == MODE_COMPREHENSIVE:
            return (total + TRANSFER_PENALTY_M * transfers, transfers)
        return (total, transfers)

    def _search(self) -> None:
        """Run Dijkstra's algorithm over (station, arriving line) states."""
        config = self.config
        preferred = set(config.preferred_lines)

        start: State = (self.source, None)
        root = _Label(0.0, 0, 0.0, self._key(0.0, 0.0, 0), None, None)
        self._labels[start] = root

        pq = MinPQ()
        pq.insert(root.key, start)
        done = set()

        while not pq.is_empty():
            key, state = pq.del_min()
            if state in done:
                continue
            label = self._labels[state]
            done.add(state)

            node, line_in = state
            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                line = edge.line

                # A transfer happens when the passenger changes line at a station.
                transfers = label.transfers
                if line_in is not None and line != line_in:
                    transfers += 1
                if config.max_transfers is not None and transfers > config.max_transfers:
                    continue

                dist = label.dist + edge.distance
                penalty = label.penalty
                if preferred and line not in preferred:
                    penalty += PREFERENCE_PENALTY_M

                new_key = self._key(dist, penalty, transfers)
                next_state: State = (nxt, line)
                if next_state in done:
                    continue
                existing = self._labels.get(next_state)
                if existing is None or new_key < existing.key:
                    self._labels[next_state] = _Label(
                        dist, transfers, penalty, new_key, state, edge
                    )
                    pq.insert(new_key, next_state)

        # Pick the best state for every reached station.
        best: Dict[str, State] = {}
        for state, label in self._labels.items():
            node = state[0]
            current = best.get(node)
            if current is None or label.key < self._labels[current].key:
                best[node] = state
        self._best_state = best
        self.dist_to = {node: self._labels[st].dist for node, st in best.items()}

    def has_path(self, target: str) -> bool:
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Edge]]:
        """Return the optimal station sequence and the edges used to reach ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` starts at the source
            and ends at ``target``, and ``edges`` has one fewer element than
            ``stations``.

        Raises:
            NoPathError: If the target cannot be reached within the constraints.
        """
        if target not in self._best_state:
            raise NoPathError(f"No route found to station {target!r}")
        state = self._best_state[target]
        nodes: List[str] = []
        edges: List[Edge] = []
        while True:
            label = self._labels[state]
            nodes.append(state[0])
            if label.parent is None:
                break
            edges.append(label.edge)
            state = label.parent
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of transfers on the optimal path to ``target``.

        Raises:
            NoPathError: If the target cannot be reached within the constraints.
        """
        if target not in self._best_state:
            raise NoPathError(f"No route found to station {target!r}")
        return self._labels[self._best_state[target]].transfers
