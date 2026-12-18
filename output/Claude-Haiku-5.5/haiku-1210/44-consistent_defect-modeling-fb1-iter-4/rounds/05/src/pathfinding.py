"""Shortest path computation (Dijkstra with a heap-based priority queue).

The search runs over states (station number, line used to arrive). This lets
the algorithm count line changes exactly, which is required by the
minimum-transfer and comprehensive modes.
"""

import heapq
import itertools
import math
from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in meters of equivalent cost) for each line change in comprehensive mode.
TRANSFER_PENALTY_COMPREHENSIVE_M = 1500.0
# Large weight so that one transfer outweighs any realistic distance (least_transfer mode).
TRANSFER_WEIGHT_LEXICOGRAPHIC = 1e9
# Soft penalty (meters of equivalent cost) for riding a non-preferred line.
LINE_PREFERENCE_PENALTY_M = 300.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the constraints between two stations."""


class DistanceMap(dict):
    """Dictionary of distances where unknown (unreachable) stations map to infinity."""

    def __missing__(self, key):
        return math.inf


class PathfindingConfig:
    """Options controlling the path search."""

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Binary-heap min priority queue (lazy deletion, FIFO among equal keys)."""

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, object]] = []
        self._counter = itertools.count()

    def insert(self, key: float, value: object) -> None:
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self) -> Tuple[float, object]:
        """Remove and return (key, value) with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue underflow")
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self) -> float:
        """Smallest key currently in the queue."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    @property
    def size(self) -> int:
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


class ShortestPath:
    """Dijkstra's algorithm from a single source station.

    After construction, ``dist_to`` maps each station number to the physical
    distance (meters) of its best path under the configured mode; unreachable
    stations report ``math.inf``.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if source not in graph.adjacency and source not in graph.number_to_station:
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: DistanceMap = DistanceMap()
        self._best_state: Dict[int, Tuple[int, Optional[str]]] = {}
        self._state_prev: Dict[Tuple[int, Optional[str]], Tuple[Tuple[int, Optional[str]], Edge]] = {}
        self._state_transfers: Dict[Tuple[int, Optional[str]], int] = {}
        self._run()

    # ----- algorithm ----------------------------------------------------------
    def _step_cost(self, edge: Edge, transfer: int) -> float:
        """Cost of taking an edge, according to the configured mode."""
        preference_penalty = 0.0
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            preference_penalty = LINE_PREFERENCE_PENALTY_M

        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return transfer * TRANSFER_WEIGHT_LEXICOGRAPHIC + edge.distance + preference_penalty
        if mode == MODE_COMPREHENSIVE:
            return edge.distance + transfer * TRANSFER_PENALTY_COMPREHENSIVE_M + preference_penalty
        return edge.distance + preference_penalty

    def _run(self) -> None:
        """Run Dijkstra over (station, line) states and pick the best state per station."""
        cfg = self.config
        start = (self.source, None)
        best_cost: Dict[Tuple[int, Optional[str]], float] = {start: 0.0}
        state_dist: Dict[Tuple[int, Optional[str]], float] = {start: 0.0}
        transfers: Dict[Tuple[int, Optional[str]], int] = {start: 0}
        prev: Dict[Tuple[int, Optional[str]], Tuple[Tuple[int, Optional[str]], Edge]] = {}
        done = set()

        queue = MinPQ()
        queue.insert(0.0, start)
        while not queue.is_empty():
            cost, state = queue.del_min()
            if state in done:
                continue  # stale entry (lazy deletion)
            done.add(state)
            node, line = state

            for edge in self.graph.adjacent_edges(node):
                transfer = 1 if (line is not None and line != edge.line) else 0
                new_transfers = transfers[state] + transfer
                if cfg.max_transfers is not None and new_transfers > cfg.max_transfers:
                    continue
                next_state = (edge.dest, edge.line)
                if next_state in done:
                    continue
                new_cost = cost + self._step_cost(edge, transfer)
                if new_cost < best_cost.get(next_state, math.inf):
                    best_cost[next_state] = new_cost
                    state_dist[next_state] = state_dist[state] + edge.distance
                    transfers[next_state] = new_transfers
                    prev[next_state] = (state, edge)
                    queue.insert(new_cost, next_state)

        # Choose the best state for every reachable station.
        best_for_node: Dict[int, Tuple[Tuple[float, int], Tuple[int, Optional[str]]]] = {}
        for state, state_cost in best_cost.items():
            node = state[0]
            key = (state_cost, transfers[state])
            if node not in best_for_node or key < best_for_node[node][0]:
                best_for_node[node] = (key, state)

        for node, (_, state) in best_for_node.items():
            self._best_state[node] = state
            self.dist_to[node] = state_dist[state]

        self._state_prev = prev
        self._state_transfers = transfers

    # ----- queries ------------------------------------------------------------
    def has_path(self, target: int) -> bool:
        """True if the target station is reachable under the constraints."""
        return target in self._best_state

    def _require_state(self, target: int) -> Tuple[int, Optional[str]]:
        if target not in self._best_state:
            raise PathNotFoundError(f"No path found to station number {target}")
        return self._best_state[target]

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return (station numbers from source to target, edges along the path)."""
        state = self._require_state(target)
        edges: List[Edge] = []
        current = state
        while current in self._state_prev:
            previous_state, edge = self._state_prev[current]
            edges.append(edge)
            current = previous_state
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of line changes on the path to the target station."""
        state = self._require_state(target)
        return self._state_transfers[state]
