"""Shortest path computation using Dijkstra's algorithm and a binary-heap priority queue.

Search runs over states (station, arrival line). This lets the algorithm detect
line changes (transfers) at interchange stations and apply transfer-aware costs.

Modes:
    shortest_distance: cost = total meters.
    least_transfer:    cost = meters + LEAST_TRANSFER_WEIGHT per transfer
                       (meters only break ties between equal transfer counts).
    comprehensive:     cost = meters + COMPREHENSIVE_TRANSFER_PENALTY_M per transfer.
Line preference: when preferred lines are set, edges on other lines receive
PREFERRED_LINE_PENALTY_M extra cost (a soft preference, not a hard filter).
"""

import itertools
import math

from models import Graph

LEAST_TRANSFER_WEIGHT = 1.0e7
COMPREHENSIVE_TRANSFER_PENALTY_M = 1500.0
PREFERRED_LINE_PENALTY_M = 1000.0
MODES = ("shortest_distance", "least_transfer", "comprehensive")


class MinPQ:
    """Binary min-heap priority queue.

    Each entry is stored as [priority, sequence, item]; the sequence number
    keeps ordering deterministic and avoids comparing items directly.

    Attributes:
        heap: Internal list representing the binary heap.
        size: Number of entries currently stored (property).
    """

    def __init__(self) -> None:
        self.heap = []
        self._seq = itertools.count()

    @property
    def size(self) -> int:
        """Number of items in the queue."""
        return len(self.heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self.heap

    def insert(self, priority: float, item) -> None:
        """Insert an item with the given priority in O(log n)."""
        self.heap.append([priority, next(self._seq), item])
        self._sift_up(len(self.heap) - 1)

    def min_priority(self) -> float:
        """Return the smallest priority without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def del_min(self):
        """Remove and return (priority, item) with the smallest priority in O(log n)."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sift_down(0)
        return top[0], top[2]

    def _less(self, i: int, j: int) -> bool:
        return (self.heap[i][0], self.heap[i][1]) < (self.heap[j][0], self.heap[j][1])

    def _swap(self, i: int, j: int) -> None:
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]

    def _sift_up(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k: int) -> None:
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


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of MODES.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: Line names that are preferred (may be empty).
    """

    def __init__(self, mode: str = "shortest_distance", max_transfers=None,
                 preferred_lines=None) -> None:
        if mode not in MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class ShortestPath:
    """Dijkstra-based single-source shortest path computation.

    Attributes:
        dist_to: Mapping station number -> real travelled distance in meters of
            the selected path from the source.
    """

    def __init__(self, graph: Graph, source: int, config=None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._cost = {}   # state -> accumulated search cost
        self._meta = {}   # state -> (transfers, meters, edge used, previous state)
        self._best = {}   # station number -> best (lowest cost) state at that station
        self._run()

    def _step_cost(self, edge, transfer: bool) -> float:
        """Compute the search cost of traversing one edge."""
        cost = edge.weight
        mode = self.config.mode
        if transfer:
            if mode == "least_transfer":
                cost += LEAST_TRANSFER_WEIGHT
            elif mode == "comprehensive":
                cost += COMPREHENSIVE_TRANSFER_PENALTY_M
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += PREFERRED_LINE_PENALTY_M
        return cost

    def _run(self) -> None:
        start = (self.source, None)
        self._cost[start] = 0.0
        self._meta[start] = (0, 0.0, None, None)
        pq = MinPQ()
        pq.insert(0.0, start)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > self._cost[state]:
                continue  # stale queue entry
            vertex, line = state
            if vertex not in self._best:
                # States are settled in nondecreasing cost order, so the first
                # settled state of a station is its cheapest.
                self._best[vertex] = state
            transfers, meters, _, _ = self._meta[state]

            for edge in self.graph.neighbors(vertex):
                transfer = line is not None and edge.line != line
                new_transfers = transfers + 1 if transfer else transfers
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                step = self._step_cost(edge, transfer)
                if step < 0:
                    raise ValueError(f"negative edge weight encountered: {edge!r}")
                other = edge.other(vertex)
                nxt = (other, edge.line)
                new_cost = cost + step
                if new_cost < self._cost.get(nxt, math.inf):
                    self._cost[nxt] = new_cost
                    self._meta[nxt] = (new_transfers, meters + edge.weight, edge, state)
                    pq.insert(new_cost, nxt)

        for vertex, state in self._best.items():
            self.dist_to[vertex] = self._meta[state][1]

    def is_reachable(self, target: int) -> bool:
        """Return True if ``target`` can be reached from the source."""
        return target in self._best

    def path_with_edges(self, target: int):
        """Reconstruct the path from the source to ``target``.

        Returns:
            (list of station numbers from source to target, list of Edge objects
            traversed in order). Both lists are empty if the target is unreachable.
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        current = state
        while current is not None:
            stations.append(current[0])
            _, _, edge, previous = self._meta[current]
            if edge is not None:
                edges.append(edge)
            current = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        state = self._best.get(target)
        if state is None:
            return 0
        return self._meta[state][0]
