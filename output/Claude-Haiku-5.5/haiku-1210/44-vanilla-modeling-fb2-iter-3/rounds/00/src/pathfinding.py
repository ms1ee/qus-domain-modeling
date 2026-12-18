"""Shortest path computation with Dijkstra's algorithm and a binary-heap priority queue.

Supported modes:
    shortest_distance : minimise total distance (meters).
    least_transfer    : minimise number of line changes, tie-break by distance.
    comprehensive     : composite score = distance + TRANSFER_PENALTY_M per transfer.

Line preference: edges on lines outside ``preferred_lines`` receive a
PREFERENCE_PENALTY_M surcharge (only when preferred_lines is non-empty).
Maximum transfers: states that would exceed ``max_transfers`` line changes are pruned.
"""

from typing import Any, Dict, List, Optional, Tuple

from models import Edge, Graph

MODES = ("shortest_distance", "least_transfer", "comprehensive")
COMPOSITE_TRANSFER_PENALTY_M = 1500.0
LEXICOGRAPHIC_TRANSFER_WEIGHT = 1e9
PREFERENCE_PENALTY_M = 500.0


class MinPQ:
    """Binary min-heap priority queue of (priority, value) pairs."""

    def __init__(self) -> None:
        self.heap: List[Tuple[float, Any]] = []

    @property
    def size(self) -> int:
        """Number of items in the queue."""
        return len(self.heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self.heap

    def insert(self, priority: float, value: Any) -> None:
        """Insert a value with the given priority in O(log n)."""
        self.heap.append((priority, value))
        self._swim(len(self.heap) - 1)

    def min_priority(self) -> float:
        """Return the smallest priority without removing it."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        return self.heap[0][0]

    def min_value(self) -> Any:
        """Return the value with the smallest priority without removing it."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        return self.heap[0][1]

    def del_min(self) -> Tuple[float, Any]:
        """Remove and return the (priority, value) pair with the smallest priority."""
        if self.is_empty():
            raise IndexError("MinPQ is empty")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sink(0)
        return top

    def _less(self, i: int, j: int) -> bool:
        return self.heap[i][0] < self.heap[j][0]

    def _swap(self, i: int, j: int) -> None:
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k: int) -> None:
        n = len(self.heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of MODES.
        max_transfers: maximum allowed transfers, or None for unlimited.
        preferred_lines: list of preferred line names.
    """

    def __init__(self, mode: str = "shortest_distance",
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based optimal path search from a source station.

    The search runs over states (station, arrival line, transfers so far) so
    that transfer counts can be optimised and limited. ``dist_to`` stores, for
    each station, the optimisation cost of the best path (equal to the distance
    in meters in ``shortest_distance`` mode without preference penalties).

    Attributes:
        dist_to: dict station number -> best cost.
        edge_to: dict station number -> last edge of the best path into the station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self.edge_to: Dict[int, Edge] = {}
        self._best_state: Dict[int, tuple] = {}
        self._parent: Dict[tuple, Optional[Tuple[tuple, Edge]]] = {}
        self._state_cost: Dict[tuple, float] = {}
        self._state_transfers: Dict[tuple, int] = {}
        self._run()

    # ------------------------------------------------------------ search core
    def _edge_cost(self, edge: Edge, transfer_increment: int) -> float:
        """Cost of traversing ``edge`` under the configured mode and preferences."""
        cost = edge.distance
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += PREFERENCE_PENALTY_M
        if self.config.mode == "least_transfer":
            cost += transfer_increment * LEXICOGRAPHIC_TRANSFER_WEIGHT
        elif self.config.mode == "comprehensive":
            cost += transfer_increment * COMPOSITE_TRANSFER_PENALTY_M
        return cost

    def _run(self) -> None:
        max_t = self.config.max_transfers
        # Transfer count is part of the state key only when a limit must be enforced.
        use_t_in_key = max_t is not None

        def make_key(node: int, line: Optional[str], transfers: int) -> tuple:
            return (node, line, transfers if use_t_in_key else 0)

        start = make_key(self.source, None, 0)
        self._state_cost[start] = 0.0
        self._state_transfers[start] = 0
        self._parent[start] = None

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()

        while not pq.is_empty():
            cost, key = pq.del_min()
            if key in settled or cost > self._state_cost[key]:
                continue
            settled.add(key)
            node, line, _ = key
            transfers = self._state_transfers[key]

            if node not in self.dist_to:
                self.dist_to[node] = cost
                self._best_state[node] = key

            for edge in self.graph.neighbors(node):
                nxt = edge.other(node)
                inc = 1 if (line is not None and line != edge.line) else 0
                new_transfers = transfers + inc
                if max_t is not None and new_transfers > max_t:
                    continue
                new_key = make_key(nxt, edge.line, new_transfers)
                if new_key in settled:
                    continue
                new_cost = cost + self._edge_cost(edge, inc)
                if new_key not in self._state_cost or new_cost < self._state_cost[new_key]:
                    self._state_cost[new_key] = new_cost
                    self._state_transfers[new_key] = new_transfers
                    self._parent[new_key] = (key, edge)
                    pq.insert(new_cost, new_key)

    # ------------------------------------------------------------ public API
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return (station numbers, edges) of the optimal path from source to target.

        Returns ([], []) if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        key = self._best_state[target]
        nodes = [target]
        edges: List[Edge] = []
        while True:
            parent = self._parent[key]
            if parent is None:
                break
            parent_key, edge = parent
            edges.append(edge)
            nodes.append(parent_key[0])
            key = parent_key
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes along the optimal path to target."""
        _, edges = self.path_with_edges(target)
        return sum(1 for a, b in zip(edges, edges[1:]) if a.line != b.line)

    def get_path_distance(self, target: int) -> float:
        """Return the total physical distance in meters along the optimal path."""
        _, edges = self.path_with_edges(target)
        return sum(e.distance for e in edges)
