"""Shortest path computation with Dijkstra's algorithm over the subway graph."""
from __future__ import annotations

import heapq
import itertools
from typing import Any, Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES: Tuple[str, ...] = (
    MODE_SHORTEST_DISTANCE,
    MODE_LEAST_TRANSFER,
    MODE_COMPREHENSIVE,
)

# Extra cost (in meters-equivalent) added for every line change in comprehensive mode.
COMPREHENSIVE_TRANSFER_PENALTY_M = 1000.0
# Very large cost per transfer so that least_transfer mode minimises transfers first.
LEAST_TRANSFER_PENALTY_M = 1e9
# Extra cost added for every edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 300.0

# A search state is (station number, line used to arrive, transfers so far).
State = Tuple[int, Optional[str], int]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum number of allowed line changes, or None for no limit.
        preferred_lines: Lines that are preferred; edges on other lines are penalised.
    """

    def __init__(self, mode: str = MODE_COMPREHENSIVE, max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and (not isinstance(max_transfers, int) or max_transfers < 0):
            raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Binary-heap min priority queue.

    Items with equal keys are dequeued in insertion order. Decrease-key is
    implemented by inserting a new entry and skipping stale entries later.
    """

    def __init__(self, capacity: int = 16) -> None:
        self._heap: List[Tuple[float, int, Any]] = []
        self._seq = itertools.count()
        self._capacity = max(1, int(capacity))

    @property
    def size(self) -> int:
        return len(self._heap)

    @property
    def capacity(self) -> int:
        return max(self._capacity, len(self._heap))

    def is_empty(self) -> bool:
        return not self._heap

    def insert(self, item: Any, key: float) -> None:
        heapq.heappush(self._heap, (key, next(self._seq), item))

    def min_key(self) -> float:
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self) -> Any:
        """Remove and return the item with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        _, _, item = heapq.heappop(self._heap)
        return item


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    The search runs over states (station, arrival line, transfers) so that
    line changes can be counted and constrained. Costs depend on the mode:

    * shortest_distance: cost = distance in meters.
    * least_transfer: transfers dominate, distance breaks ties.
    * comprehensive: distance plus a penalty for each transfer.

    Attributes:
        dist_to: Actual travelled distance (meters) to each reachable station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.mode = self.config.mode
        self.dist_to: Dict[int, float] = {}
        self._transfers: Dict[int, int] = {}
        self._final_state: Dict[int, State] = {}
        self._pred: Dict[State, Tuple[Optional[State], Optional[Edge]]] = {}
        self._transfer_limit = self._compute_transfer_limit()
        self._run()

    def _compute_transfer_limit(self) -> int:
        """Maximum transfers allowed during the search."""
        if self.config.max_transfers is not None:
            return self.config.max_transfers
        # Without a user limit, a path never needs more changes than there are lines.
        return max(1, len({edge.line for edge in self.graph.edges()}))

    def _transfer_penalty(self) -> float:
        if self.mode == MODE_LEAST_TRANSFER:
            return LEAST_TRANSFER_PENALTY_M
        if self.mode == MODE_COMPREHENSIVE:
            return COMPREHENSIVE_TRANSFER_PENALTY_M
        return 0.0

    def _edge_cost(self, edge: Edge, is_transfer: bool) -> float:
        """Cost of traversing an edge, including mode and preference penalties."""
        cost = edge.weight
        if is_transfer:
            cost += self._transfer_penalty()
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += PREFERENCE_PENALTY_M
        return cost

    def _run(self) -> None:
        """Execute label-setting Dijkstra over the state space."""
        start: State = (self.source, None, 0)
        labels: Dict[State, Tuple[float, float]] = {start: (0.0, 0.0)}  # state -> (cost, distance)
        self._pred[start] = (None, None)

        pq = MinPQ()
        pq.insert(start, 0.0)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue  # stale queue entry
            settled.add(state)

            node, line, transfers = state
            cost, dist = labels[state]
            if node not in self._final_state:
                self._final_state[node] = state
                self.dist_to[node] = dist
                self._transfers[node] = transfers

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                is_transfer = line is not None and line != edge.line
                new_transfers = (transfers + 1) if is_transfer else transfers
                if new_transfers > self._transfer_limit:
                    continue
                new_state: State = (nxt, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_cost = cost + self._edge_cost(edge, is_transfer)
                old = labels.get(new_state)
                if old is None or new_cost < old[0]:
                    labels[new_state] = (new_cost, dist + edge.weight)
                    self._pred[new_state] = (state, edge)
                    pq.insert(new_state, new_cost)

    def has_path_to(self, target: int) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._final_state

    def get_transfer_count(self, target: int) -> int:
        """Number of line changes on the chosen path to target, or -1 if unreachable."""
        return self._transfers.get(target, -1)

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Reconstruct the path to target.

        Returns:
            A pair (station numbers from source to target, edges along the path).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._final_state:
            return [], []
        nodes: List[int] = []
        edges: List[Edge] = []
        state: Optional[State] = self._final_state[target]
        while state is not None:
            nodes.append(state[0])
            prev, edge = self._pred[state]
            if prev is None:
                break
            edges.append(edge)  # type: ignore[arg-type]
            state = prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges
