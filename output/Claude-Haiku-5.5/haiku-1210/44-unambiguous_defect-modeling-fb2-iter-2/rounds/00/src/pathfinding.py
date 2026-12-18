"""Shortest path computation on the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (``MinPQ``).
Three query modes are supported:

* ``shortest_distance``  - minimise total distance in meters.
* ``least_transfer``     - minimise the number of line changes, using distance
                           as a tie-breaker.
* ``comprehensive``      - distance plus a penalty per transfer, giving a route
                           that is generally good in both respects.

Line preferences add a soft penalty for riding lines that are not preferred
(in the transfer-aware modes). ``max_transfers`` prunes any route that would
exceed the transfer limit.

Transfer counting is tracked along the search tree: a transfer happens when
the line of an edge differs from the line of the preceding edge on the path.
"""

from typing import Dict, List, Optional, Set, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added for each transfer in comprehensive mode (meters-equivalent).
TRANSFER_PENALTY_M = 1000.0
# Cost added for each edge on a non-preferred line (meters-equivalent).
PREFERENCE_PENALTY_M = 800.0
# Cost added for each transfer in least_transfer mode; large enough that the
# transfer count dominates the distance component.
LEAST_TRANSFER_WEIGHT_M = 1.0e9


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``VALID_MODES``.
        max_transfers: maximum allowed transfers, or ``None`` for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(
        self,
        mode: str = MODE_COMPREHENSIVE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(
                f"unknown mode '{mode}', expected one of: {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Binary min-heap priority queue.

    Items are stored as ``(key, sequence, item)`` triples; the sequence number
    keeps ordering deterministic for equal keys and avoids comparing items.
    """

    def __init__(self) -> None:
        self.heap: List[Tuple[float, int, object]] = []
        self._seq = 0

    @property
    def size(self) -> int:
        return len(self.heap)

    def is_empty(self) -> bool:
        return not self.heap

    def insert(self, key: float, item: object) -> None:
        """Insert an item with the given priority key. O(log n)."""
        self.heap.append((key, self._seq, item))
        self._seq += 1
        self._swim(len(self.heap) - 1)

    def min_key(self) -> float:
        """Return the smallest key without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def del_min(self) -> Tuple[float, object]:
        """Remove and return ``(key, item)`` with the smallest key. O(log n)."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sink(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        return (self.heap[i][0], self.heap[i][1]) < (self.heap[j][0], self.heap[j][1])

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
            left = 2 * k + 1
            right = left + 1
            smallest = k
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == k:
                break
            self._swap(k, smallest)
            k = smallest


class ShortestPath:
    """Dijkstra's single-source shortest path computation.

    Attributes:
        graph: the graph searched.
        source: source station number.
        config: the ``PathfindingConfig`` used.
        mode: the query mode (copied from config).
        dist_to: station number -> search cost of the best path found.
        edge_to: station number -> the edge leading to it on the best path.
        transfers: station number -> number of transfers on the best path.
        pq: the priority queue used during the search.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_station(source):
            raise ValueError(f"unknown source station number {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.mode = self.config.mode
        self.dist_to: Dict[int, float] = {}
        self.edge_to: Dict[int, Edge] = {}
        self.transfers: Dict[int, int] = {}
        self.pq = MinPQ()
        self._run()

    def _run(self) -> None:
        """Execute Dijkstra's algorithm with lazy deletion in the priority queue."""
        self.dist_to = {self.source: 0.0}
        self.transfers = {self.source: 0}
        done: Set[int] = set()
        self.pq.insert(0.0, self.source)
        preferred = set(self.config.preferred_lines)
        limit = self.config.max_transfers

        while not self.pq.is_empty():
            _, node = self.pq.del_min()
            if node in done:
                continue
            done.add(node)
            prev_edge = self.edge_to.get(node)

            for edge in self.graph.neighbors(node):
                nxt = edge.dest
                if nxt in done:
                    continue
                is_transfer = prev_edge is not None and prev_edge.line != edge.line
                new_transfers = self.transfers[node] + (1 if is_transfer else 0)
                if limit is not None and new_transfers > limit:
                    continue
                new_cost = self.dist_to[node] + self._edge_cost(edge, is_transfer, preferred)
                if nxt not in self.dist_to or new_cost < self.dist_to[nxt]:
                    self.dist_to[nxt] = new_cost
                    self.edge_to[nxt] = edge
                    self.transfers[nxt] = new_transfers
                    self.pq.insert(new_cost, nxt)

    def _edge_cost(self, edge: Edge, is_transfer: bool, preferred: Set[str]) -> float:
        """Compute the search cost of traversing ``edge`` in the current mode."""
        if self.mode == MODE_SHORTEST_DISTANCE:
            return edge.weight
        cost = edge.weight
        if preferred and edge.line not in preferred:
            cost += PREFERENCE_PENALTY_M
        if is_transfer:
            if self.mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT_M
            else:
                cost += TRANSFER_PENALTY_M
        return cost

    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source within the limits."""
        return target == self.source or target in self.edge_to

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Reconstruct the path to ``target``.

        Returns:
            ``(station_numbers, edges)`` ordered from source to target. The
            station list has one more element than the edge list. Returns
            ``([], [])`` if the target is unreachable.
        """
        if not self.has_path(target):
            return [], []
        nodes = [target]
        edges: List[Edge] = []
        node = target
        while node != self.source:
            edge = self.edge_to[node]
            edges.append(edge)
            node = edge.source
            nodes.append(node)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target``."""
        if not self.has_path(target):
            return 0
        return self.transfers.get(target, 0)

    def get_distance(self, target: int) -> float:
        """Return the actual travelled distance in meters to ``target``."""
        _, edges = self.path_with_edges(target)
        return float(sum(edge.distance for edge in edges))
