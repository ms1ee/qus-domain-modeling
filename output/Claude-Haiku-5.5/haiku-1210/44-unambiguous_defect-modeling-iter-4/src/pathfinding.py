"""Shortest-path computation on the subway graph.

Contains a binary-heap priority queue (:class:`MinPQ`), path configuration
(:class:`PathfindingConfig`), and Dijkstra's algorithm (:class:`ShortestPath`).
"""

from __future__ import annotations

from models import Edge, Graph, InvalidQueryError

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Extra cost (in meters-equivalent) charged for every line change in
# comprehensive mode, so the search prefers fewer transfers when reasonable.
TRANSFER_PENALTY_METERS = 1500.0
# Multiplier applied to the cost of edges on a preferred line (non-shortest modes).
PREFERRED_LINE_FACTOR = 0.9


class MinPQ:
    """Min-priority queue implemented as a binary heap.

    Items are stored as ``(key, item)`` pairs; the smallest key is at the
    root. ``insert`` and ``del_min`` run in ``O(log n)``.
    """

    def __init__(self):
        self.heap: list[tuple] = []
        self.size: int = 0

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return self.size == 0

    def min_key(self):
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def insert(self, key, item) -> None:
        """Insert an item with the given priority key."""
        self.heap.append((key, item))
        self.size += 1
        self._swim(self.size - 1)

    def del_min(self):
        """Remove and return the ``(key, item)`` pair with the smallest key."""
        if self.is_empty():
            raise IndexError("priority queue is empty")
        top = self.heap[0]
        last = self.heap.pop()
        self.size -= 1
        if self.size > 0:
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
        while True:
            left = 2 * k + 1
            if left >= self.size:
                break
            child = left
            right = left + 1
            if right < self.size and self._less(right, left):
                child = right
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child


class PathfindingConfig:
    """Settings that control how routes are computed.

    Attributes:
        mode: one of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: maximum allowed line changes, or None for no limit.
        preferred_lines: lines whose segments receive a cost discount in
            non-shortest modes.
    """

    def __init__(self, mode: str = "shortest_distance", max_transfers=None,
                 preferred_lines=None):
        if mode not in VALID_MODES:
            raise InvalidQueryError(
                f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise InvalidQueryError("max_transfers must be an integer")
            if max_transfers < 0:
                raise InvalidQueryError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra's algorithm over a :class:`Graph` from a single source.

    Labels are compared by a mode-dependent key:

    * ``shortest_distance``: accumulated distance in meters.
    * ``least_transfer``: ``(transfer_count, accumulated_cost)`` tuple.
    * ``comprehensive``: accumulated cost including a per-transfer penalty.

    Transfers are counted at interior stations where the line changes. Each
    station keeps the best label found, so the result is a label-setting
    approximation that is exact for shortest distance.

    Attributes:
        dist_to: station number -> distance in meters along the chosen path.
        edge_to: station number -> incoming Edge on the chosen path.
    """

    algorithm = "Dijkstra"

    def __init__(self, graph: Graph, source: int, config: PathfindingConfig | None = None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source!r} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {source: 0.0}
        self.edge_to: dict[int, Edge] = {}
        self._transfers: dict[int, int] = {source: 0}
        self._cost: dict[int, float] = {source: 0.0}
        self._key: dict[int, object] = {source: self._make_key(0, 0.0)}
        self._run()

    def _make_key(self, transfers: int, cost: float):
        if self.config.mode == "least_transfer":
            return (transfers, cost)
        return cost

    def _edge_cost(self, edge: Edge) -> float:
        if self.config.mode != "shortest_distance" and edge.line in self.config.preferred_lines:
            return edge.weight * PREFERRED_LINE_FACTOR
        return edge.weight

    def _run(self) -> None:
        pq = MinPQ()
        pq.insert(self._key[self.source], self.source)
        done: set[int] = set()
        limit = self.config.max_transfers
        comprehensive = self.config.mode == "comprehensive"

        while not pq.is_empty():
            key, vertex = pq.del_min()
            if vertex in done or key != self._key[vertex]:
                continue  # stale queue entry
            done.add(vertex)

            for edge in self.graph.neighbors(vertex):
                nxt = edge.dest
                if nxt in done:
                    continue
                transferred = vertex != self.source and self.edge_to[vertex].line != edge.line
                transfers = self._transfers[vertex] + (1 if transferred else 0)
                if limit is not None and transfers > limit:
                    continue
                cost = self._cost[vertex] + self._edge_cost(edge)
                if transferred and comprehensive:
                    cost += TRANSFER_PENALTY_METERS
                new_key = self._make_key(transfers, cost)
                if nxt not in self._key or new_key < self._key[nxt]:
                    self._key[nxt] = new_key
                    self._cost[nxt] = cost
                    self._transfers[nxt] = transfers
                    self.dist_to[nxt] = self.dist_to[vertex] + edge.weight
                    self.edge_to[nxt] = edge
                    pq.insert(new_key, nxt)

    def has_path_to(self, target: int) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._key

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return ``(station_numbers, edges)`` from source to target.

        Returns ``([], [])`` if the target is unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        stations = [target]
        edges: list[Edge] = []
        vertex = target
        while vertex != self.source:
            edge = self.edge_to[vertex]
            edges.append(edge)
            vertex = edge.source
            stations.append(vertex)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to the target.

        Returns 0 if the target is unreachable or equals the source.
        """
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, nxt in zip(edges, edges[1:]) if prev.line != nxt.line)
