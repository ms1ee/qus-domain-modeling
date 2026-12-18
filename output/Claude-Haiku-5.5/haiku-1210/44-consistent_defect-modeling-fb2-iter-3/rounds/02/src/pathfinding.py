"""Shortest path computation over the subway graph using Dijkstra's algorithm.

The search runs over states ``(station_number, line_used_to_arrive)`` so that
line changes (transfers) can be counted and penalised exactly. Every state is
settled at most once, and a binary-heap priority queue (``MinPQ``) is used so
the complexity stays O((V + E) log V) in terms of the state graph.
"""

import heapq
import itertools
from typing import Any, Dict, List, Optional, Tuple

from models import Edge, Graph

# Supported path query modes.
MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Lexicographic weight of one transfer in least-transfer mode (meters).
# Larger than any realistic total distance, so transfers dominate the cost.
TRANSFER_LEXICOGRAPHIC_WEIGHT = 1e9

# Composite-score penalty for one transfer in comprehensive mode, expressed in
# meters: 5 minutes of transfer time at 1.5 minutes per kilometer.
COMPREHENSIVE_TRANSFER_PENALTY_M = 5.0 / 1.5 * 1000.0

# Soft penalty (meters) for riding a segment that is not on a preferred line.
PREFERENCE_PENALTY_M = 300.0


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers; other lines are penalised.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Binary-heap min priority queue with lazy deletion semantics.

    Items with equal keys are returned in insertion order.
    """

    def __init__(self):
        self._heap: List[Tuple[float, int, Any]] = []
        self._counter = itertools.count()

    def insert(self, key: float, item: Any) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self) -> Tuple[float, Any]:
        """Remove and return the (key, item) pair with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self) -> float:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


State = Tuple[str, Optional[str]]


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Args:
        graph: The subway graph.
        source: Station number of the starting station.
        config: Path query configuration (defaults to shortest-distance mode).

    Attributes:
        dist_to: Best accumulated cost per reachable station number. The cost
            equals the distance in meters in shortest-distance mode and a
            composite score in the other modes.
    """

    def __init__(self, graph: Graph, source: str, config: Optional[PathfindingConfig] = None):
        if not graph.has_node(source):
            raise ValueError(f"Source station '{source}' is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()

        self.dist_to: Dict[str, float] = {}
        self._state_cost: Dict[State, float] = {}
        self._state_transfers: Dict[State, int] = {}
        self._state_prev: Dict[State, Tuple[State, Edge]] = {}
        self._best_state: Dict[str, State] = {}
        self._run()

    # -- core algorithm -----------------------------------------------------

    def _edge_cost(self, edge: Edge, transfer_delta: int) -> float:
        """Compute the cost contributed by traversing ``edge``."""
        cost = float(edge.weight)
        if self.config.mode == MODE_LEAST_TRANSFER:
            cost += transfer_delta * TRANSFER_LEXICOGRAPHIC_WEIGHT
        elif self.config.mode == MODE_COMPREHENSIVE:
            cost += transfer_delta * COMPREHENSIVE_TRANSFER_PENALTY_M
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += PREFERENCE_PENALTY_M
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, arriving line) states."""
        start: State = (self.source, None)
        self._state_cost[start] = 0.0
        self._state_transfers[start] = 0
        self._best_state[self.source] = start

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled or cost > self._state_cost[state]:
                continue
            settled.add(state)

            node, line_in = state
            transfers = self._state_transfers[state]

            for edge in self.graph.adj(node):
                # Boarding a different line than the one we arrived on is a transfer.
                delta = 1 if (line_in is not None and edge.line != line_in) else 0
                new_transfers = transfers + delta
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_state: State = (edge.dest, edge.line)
                new_cost = cost + self._edge_cost(edge, delta)
                if new_state in settled:
                    continue
                if new_state not in self._state_cost or new_cost < self._state_cost[new_state]:
                    self._state_cost[new_state] = new_cost
                    self._state_transfers[new_state] = new_transfers
                    self._state_prev[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

                    best = self._best_state.get(edge.dest)
                    if best is None or new_cost < self._state_cost[best]:
                        self._best_state[edge.dest] = new_state

        self.dist_to = {node: self._state_cost[st] for node, st in self._best_state.items()}

    # -- queries ------------------------------------------------------------

    def has_path_to(self, target: str) -> bool:
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Edge]]:
        """Reconstruct the optimal path from the source to ``target``.

        Returns:
            A tuple (stations, edges) where stations is the list of station
            numbers from source to target and edges are the traversed edges in
            the same order. Both lists are empty if the target is unreachable.
        """
        if not self.has_path_to(target):
            return [], []

        state = self._best_state[target]
        nodes: List[str] = []
        edges: List[Edge] = []
        while True:
            nodes.append(state[0])
            prev = self._state_prev.get(state)
            if prev is None:
                break
            prev_state, edge = prev
            edges.append(edge)
            state = prev_state

        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes on the optimal path to ``target``."""
        if not self.has_path_to(target):
            return 0
        return self._state_transfers[self._best_state[target]]

    def distance_to(self, target: str) -> int:
        """Return the actual physical distance in meters to ``target`` (0 if unreachable)."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)
