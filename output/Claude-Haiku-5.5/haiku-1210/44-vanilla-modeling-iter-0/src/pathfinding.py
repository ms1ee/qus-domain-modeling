"""Shortest-path computation on the subway graph using Dijkstra's algorithm.

Dijkstra runs over states (station number, line used to arrive). Changing
lines at a station counts as a transfer. This allows the three query modes:
    shortest_distance : minimise total metres
    least_transfer    : minimise transfers, then metres
    comprehensive     : minimise metres + TRANSFER_PENALTY_METERS * transfers
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

TRANSFER_PENALTY_METERS = 1000.0          # composite-score cost of one transfer
LINE_PREFERENCE_PENALTY_METERS = 100.0    # soft cost for riding a non-preferred line

State = Tuple[int, Optional[str]]
Cost = Tuple[float, float]
_ZERO_COST: Cost = (0.0, 0.0)


class NoPathError(Exception):
    """Raised when no path satisfying the query constraints exists."""


class PathfindingConfig:
    """Settings controlling path search.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines favoured by the search (soft preference).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and (not isinstance(max_transfers, int) or max_transfers < 0):
            raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary min-heap priority queue (keys are compared, items are carried along).

    Provides O(log n) insert and delete-min, which gives Dijkstra its
    O((V+E) log V) running time.
    """

    def __init__(self) -> None:
        self._keys: list = []
        self._items: list = []

    @property
    def size(self) -> int:
        """Number of elements in the queue."""
        return len(self._keys)

    def is_empty(self) -> bool:
        """Return True if the queue has no elements."""
        return not self._keys

    def insert(self, item, key) -> None:
        """Insert an item with the given priority key."""
        self._keys.append(key)
        self._items.append(item)
        self._swim(len(self._keys) - 1)

    def min_item(self):
        """Return the item with the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        return self._items[0]

    def min_key(self):
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        return self._keys[0]

    def del_min(self):
        """Remove and return the item with the smallest key."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        top = self._items[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._items.pop()
        if self._keys:
            self._sink(0)
        return top

    def _less(self, i: int, j: int) -> bool:
        return self._keys[i] < self._keys[j]

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(k, child)
                k = child
            else:
                break


class ShortestPath:
    """Dijkstra shortest-path computation from one source station.

    Attributes:
        source: Source station number.
        config: The PathfindingConfig in use.
        dist_to: Actual distance in meters of the best path to each reachable station.
        algorithm: Name of the algorithm (always "Dijkstra").
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.algorithm = "Dijkstra"
        self.dist_to: Dict[int, float] = {}
        self._state_cost: Dict[State, Cost] = {}
        self._state_dist: Dict[State, float] = {}
        self._state_trans: Dict[State, int] = {}
        self._edge_to: Dict[State, Tuple[State, Edge]] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    def _step_cost(self, transfer: bool, edge: Edge) -> Cost:
        """Return the cost contribution of traversing an edge under the active mode."""
        penalty = 0.0
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            penalty = LINE_PREFERENCE_PENALTY_METERS
        transfer_flag = 1 if transfer else 0
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfer_flag), edge.distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (edge.distance + penalty + TRANSFER_PENALTY_METERS * transfer_flag, 0.0)
        return (edge.distance + penalty, 0.0)

    def _run(self) -> None:
        """Execute Dijkstra over (station, line) states and fill the result tables."""
        start: State = (self.source, None)
        self._state_cost[start] = _ZERO_COST
        self._state_dist[start] = 0.0
        self._state_trans[start] = 0

        max_transfers = self.config.max_transfers
        pq = MinPQ()
        pq.insert(start, _ZERO_COST)
        finalized = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in finalized:
                continue
            finalized.add(state)
            node, arrival_line = state
            cost_here = self._state_cost[state]

            for edge in self.graph.adjacent(node):
                nxt_node = Graph.other_end(edge, node)
                transfer = arrival_line is not None and arrival_line != edge.line
                transfers = self._state_trans[state] + (1 if transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state: State = (nxt_node, edge.line)
                if next_state in finalized:
                    continue
                step = self._step_cost(transfer, edge)
                new_cost = (cost_here[0] + step[0], cost_here[1] + step[1])
                old_cost = self._state_cost.get(next_state)
                if old_cost is None or new_cost < old_cost:
                    self._state_cost[next_state] = new_cost
                    self._state_dist[next_state] = self._state_dist[state] + edge.distance
                    self._state_trans[next_state] = transfers
                    self._edge_to[next_state] = (state, edge)
                    pq.insert(next_state, new_cost)

        best: Dict[int, State] = {}
        for state, cost in self._state_cost.items():
            node = state[0]
            if node not in best or cost < self._state_cost[best[node]]:
                best[node] = state
        self._best_state = best
        self.dist_to = {node: self._state_dist[st] for node, st in best.items()}

    def has_path(self, target: int) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the best path from source to target.

        Raises:
            NoPathError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise NoPathError(f"No path found to station number {target}")
        state = self._best_state[target]
        states = [state]
        edges: List[Edge] = []
        while state in self._edge_to:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            states.append(prev_state)
            state = prev_state
        states.reverse()
        edges.reverse()
        return [st[0] for st in states], edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to the target.

        Raises:
            NoPathError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise NoPathError(f"No path found to station number {target}")
        return self._state_trans[self._best_state[target]]
