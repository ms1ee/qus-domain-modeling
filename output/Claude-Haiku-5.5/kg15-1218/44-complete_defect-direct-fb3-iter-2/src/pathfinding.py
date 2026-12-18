"""Path calculation: heap-based priority queue and Dijkstra's shortest path.

Search is performed over states ``(station_number, arrival_line)`` so that line
changes (transfers) can be counted and constrained exactly.
"""

from __future__ import annotations

import heapq
import itertools
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per transfer in comprehensive mode (equivalent meters).
TRANSFER_PENALTY_M = 1000.0
# Cost added for riding an edge not on a preferred line (equivalent meters).
PREFERENCE_PENALTY_M = 300.0

State = Tuple[int, Optional[str]]
Key = Tuple[float, float, int]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines favoured during the search.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and (
            isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0
        ):
            raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items are stored with a monotonically increasing tie-breaker so that
    arbitrary (non-comparable) items never need to be compared.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Any, int, Any]] = []
        self._counter = itertools.count()

    def insert(self, key: Any, item: Any) -> None:
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def delete_min(self) -> Tuple[Any, Any]:
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self) -> Any:
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    def size(self) -> int:
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


class ShortestPath:
    """Dijkstra's algorithm from a single source station.

    Attributes:
        dist_to: Mapping from station number to the actual travelled distance (meters)
            of the best path found to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._state_key: Dict[State, Key] = {}
        self._state_info: Dict[State, Tuple[float, int, float]] = {}  # (distance, transfers, cost)
        self._parent: Dict[State, Optional[Tuple[State, Edge]]] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    # ----- cost model ---------------------------------------------------------

    def _preference_penalty(self, edge: Edge) -> float:
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            return PREFERENCE_PENALTY_M
        return 0.0

    def _edge_cost(self, edge: Edge, transfer_inc: int) -> float:
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            # Primary criterion is transfer count; distance breaks ties in the key.
            return float(transfer_inc)
        cost = edge.weight + self._preference_penalty(edge)
        if mode == MODE_COMPREHENSIVE:
            cost += transfer_inc * TRANSFER_PENALTY_M
        return cost

    # ----- Dijkstra -----------------------------------------------------------

    def _run(self) -> None:
        max_transfers = self.config.max_transfers
        start: State = (self.source, None)
        start_key: Key = (0.0, 0.0, 0)
        self._state_key[start] = start_key
        self._state_info[start] = (0.0, 0, 0.0)
        self._parent[start] = None

        pq = MinPQ()
        pq.insert(start_key, start)
        settled = set()

        while not pq.is_empty():
            key, state = pq.delete_min()
            if state in settled:
                continue
            settled.add(state)

            node, line = state
            distance, transfers, cost = self._state_info[state]
            if node not in self._best_state:
                self._best_state[node] = state

            for edge in self.graph.neighbors(node):
                nxt = edge.other(node)
                transfer_inc = 1 if (line is not None and line != edge.line) else 0
                new_transfers = transfers + transfer_inc
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_state: State = (nxt, edge.line)
                if new_state in settled:
                    continue
                new_distance = distance + edge.weight
                new_cost = cost + self._edge_cost(edge, transfer_inc)
                new_key: Key = (new_cost, new_distance, new_transfers)
                old_key = self._state_key.get(new_state)
                if old_key is not None and old_key <= new_key:
                    continue
                self._state_key[new_state] = new_key
                self._state_info[new_state] = (new_distance, new_transfers, new_cost)
                self._parent[new_state] = (state, edge)
                pq.insert(new_key, new_state)

        self.dist_to = {node: self._state_info[st][0] for node, st in self._best_state.items()}

    # ----- queries ------------------------------------------------------------

    def has_path_to(self, target: int) -> bool:
        return target in self._best_state

    def distance_to(self, target: int) -> float:
        """Return the distance to ``target`` or ``float('inf')`` if unreachable."""
        return self.dist_to.get(target, float("inf"))

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the best path from source to target.

        Returns ``([], [])`` if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes: List[int] = []
        edges: List[Edge] = []
        current: Optional[State] = state
        while current is not None:
            nodes.append(current[0])
            parent = self._parent.get(current)
            if parent is None:
                break
            parent_state, edge = parent
            edges.append(edge)
            current = parent_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to target (0 if unreachable)."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._state_info[state][1]
