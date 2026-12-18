"""Path finding: priority queue, search configuration and Dijkstra's algorithm.

The search runs over labelled states ``(station, arrival_line, transfers)`` so
that transfer limits and line preferences can be honoured exactly while still
computing the optimal path for the selected query mode.

Query modes:
    shortest_distance - minimise total travelled distance (meters)
    least_transfer    - minimise number of line changes, then distance
    comprehensive     - minimise distance plus a penalty per transfer
"""

from __future__ import annotations

import heapq
import math
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

try:
    from .errors import PathCalculationError
    from .models import Edge, Graph
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from errors import PathCalculationError
    from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

#: Extra cost (meters) added for every edge on a line not in ``preferred_lines``.
NON_PREFERRED_LINE_PENALTY_M = 1500.0

#: Cost (meters) of each transfer, used by the comprehensive mode.
TRANSFER_PENALTY_M = 1000.0

State = Tuple[str, Optional[str], int]


class PathfindingConfig:
    """Search configuration.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of line changes allowed, or None for no limit.
        preferred_lines: Lines the search prefers; empty list means no preference.
    """

    def __init__(self,
                 mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode {mode!r}; expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = [
            str(line).strip() for line in (preferred_lines or []) if str(line).strip()
        ]

    def __repr__(self) -> str:
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Min-priority queue implemented on a binary heap.

    Items are ``(key, value)`` pairs; keys are compared with ``<``. Insertion
    and removal of the minimum both run in O(log n).
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._sequence = 0
        self._peak = 0

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    @property
    def capacity(self) -> int:
        """Largest number of items the queue has held at any time."""
        return self._peak

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, key: Any, value: Any) -> None:
        """Insert ``value`` with priority ``key``."""
        self._sequence += 1
        heapq.heappush(self._heap, (key, self._sequence, value))
        if len(self._heap) > self._peak:
            self._peak = len(self._heap)

    def min(self) -> Tuple[Any, Any]:
        """Return the minimum ``(key, value)`` without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("min() called on an empty MinPQ")
        key, _, value = self._heap[0]
        return key, value

    def del_min(self) -> Tuple[Any, Any]:
        """Remove and return the minimum ``(key, value)``.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("del_min() called on an empty MinPQ")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def __len__(self) -> int:
        return len(self._heap)


class _Label(NamedTuple):
    """Best-known information for one search state."""

    distance: float      # actual travelled distance in meters
    cost: float          # search cost (distance plus preference penalties)
    transfers: int       # number of line changes so far
    key: Tuple[float, ...]  # priority used by the queue (depends on mode)


class ShortestPath:
    """Dijkstra's shortest path computed from a single source station.

    Args:
        graph: The weighted undirected subway graph.
        source: Station number of the starting station.
        config: Optional search configuration (defaults to shortest distance,
            no transfer limit, no line preference).

    Attributes:
        dist_to: Mapping from station number to the actual distance (meters)
            of the best path found from the source.
    """

    def __init__(self, graph: Graph, source: str,
                 config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise PathCalculationError(f"Source station {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[str, float] = {}
        self._labels: Dict[State, _Label] = {}
        self._parent: Dict[State, Tuple[State, Edge]] = {}
        self._best_state: Dict[str, State] = {}
        self._run()

    # ------------------------------------------------------------------ #
    # Search
    # ------------------------------------------------------------------ #
    def _key(self, cost: float, transfers: int) -> Tuple[float, ...]:
        """Priority of a state according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + transfers * TRANSFER_PENALTY_M,)
        return (cost,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over labelled states."""
        start: State = (self.source, None, 0)
        start_label = _Label(0.0, 0.0, 0, self._key(0.0, 0))
        self._labels[start] = start_label

        queue = MinPQ()
        queue.insert(start_label.key, start)

        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        settled: set = set()

        while not queue.is_empty():
            key, state = queue.del_min()
            if state in settled:
                continue
            label = self._labels[state]
            if key != label.key:
                continue  # stale queue entry
            settled.add(state)

            node, line, transfers = state
            for edge in self.graph.adj(node):
                neighbor = edge.other(node)
                changed = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + changed
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_state: State = (neighbor, edge.line, new_transfers)
                if new_state in settled:
                    continue

                penalty = NON_PREFERRED_LINE_PENALTY_M if (
                    preferred and edge.line not in preferred) else 0.0
                weight = edge.weight
                new_distance = label.distance + weight
                new_cost = label.cost + weight + penalty
                new_key = self._key(new_cost, new_transfers)

                old = self._labels.get(new_state)
                if old is None or new_key < old.key:
                    self._labels[new_state] = _Label(new_distance, new_cost,
                                                     new_transfers, new_key)
                    self._parent[new_state] = (state, edge)
                    queue.insert(new_key, new_state)

        # Select the best labelled state for every reachable station.
        for state, label in self._labels.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or label.key < self._labels[current].key:
                self._best_state[node] = state

        self.dist_to = {node: self._labels[state].distance
                        for node, state in self._best_state.items()}

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    def has_path(self, target: str) -> bool:
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best_state

    def distance_to(self, target: str) -> float:
        """Return the distance (meters) to ``target``, or infinity if unreachable."""
        return self.dist_to.get(target, math.inf)

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Edge]]:
        """Backtrack the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list
            of station numbers from source to target and ``edges`` the traversed
            edges. Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []

        state = self._best_state[target]
        nodes = [target]
        edges: List[Edge] = []
        while state in self._parent:
            prev_state, edge = self._parent[state]
            edges.append(edge)
            nodes.append(prev_state[0])
            state = prev_state

        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes on the path to ``target``."""
        _, edges = self.path_with_edges(target)
        count = 0
        for previous, current in zip(edges, edges[1:]):
            if previous.line != current.line:
                count += 1
        return count
