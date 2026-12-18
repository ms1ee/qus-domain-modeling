"""Path-finding algorithms for the subway network.

Contains:
    * ``MinPQ``: a binary-heap based min priority queue;
    * ``PathfindingConfig``: query mode and constraint settings;
    * ``ShortestPath``: Dijkstra's algorithm on a state graph whose states are
      (station, arriving line, transfers-so-far), which lets the algorithm
      account for transfers at multi-line interchange stations.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost of one transfer in the comprehensive score, expressed in meters.
TRANSFER_PENALTY_METERS = 2000
# Very large cost per transfer so that least-transfer paths dominate.
LEAST_TRANSFER_WEIGHT = 10 ** 9
# Penalty added for traversing a line not in the preferred list (meters).
# Applied only to the least_transfer and comprehensive modes.
LINE_PREFERENCE_PENALTY_METERS = 1000

State = Tuple[int, Optional[str], int]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines that are preferred; traversing other lines
            incurs a soft penalty in non-distance modes. Empty means no preference.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"Unsupported mode '{mode}'")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = [
            str(line).strip() for line in (preferred_lines or []) if str(line).strip()
        ]


class MinPQ:
    """Binary min-heap priority queue.

    Items with equal priority are dequeued in insertion order.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, Any]] = []
        self._counter = 0

    def __len__(self) -> int:
        return len(self._heap)

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def empty(self) -> bool:
        """Alias of ``is_empty``."""
        return not self._heap

    def insert(self, priority: float, item: Any) -> None:
        """Insert an item with the given priority."""
        self._heap.append((priority, self._counter, item))
        self._counter += 1
        self._sift_up(len(self._heap) - 1)

    def min(self) -> Any:
        """Return the item with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][2]

    def min_priority(self) -> float:
        """Return the smallest priority value."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self) -> Any:
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top[2]

    def _less(self, i: int, j: int) -> bool:
        return self._heap[i][:2] < self._heap[j][:2]

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k: int) -> None:
        n = len(self._heap)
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
    """Dijkstra-based path finder with transfer and preference handling.

    Attributes:
        dist_to: Actual travelled distance in meters per station number along
            the chosen optimal path.
        distance_to_m: Same as ``dist_to`` (integer meters).
        transfers_to: Number of line transfers along the chosen path.
    """

    def __init__(
        self,
        graph: Graph,
        source: int,
        config: Optional[PathfindingConfig] = None,
    ) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()

        self.dist_to: Dict[int, int] = {}
        self.distance_to_m: Dict[int, int] = {}
        self.transfers_to: Dict[int, int] = {}

        self._info: Dict[State, Tuple[float, int, int]] = {}
        self._prev_state: Dict[State, Optional[State]] = {}
        self._edge_to: Dict[State, Edge] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    def _edge_cost(self, edge: Edge, is_transfer: bool) -> float:
        """Return the search-cost increment of traversing ``edge``."""
        cost = float(edge.weight)
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return cost
        if is_transfer:
            if mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT
            elif mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_METERS
        prefs = self.config.preferred_lines
        if prefs and edge.line not in prefs:
            cost += LINE_PREFERENCE_PENALTY_METERS
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the (station, line, transfers) states."""
        max_transfers = self.config.max_transfers
        track_transfers = max_transfers is not None

        start: State = (self.source, None, 0)
        info: Dict[State, Tuple[float, int, int]] = {start: (0.0, 0, 0)}
        prev: Dict[State, Optional[State]] = {start: None}
        edge_to: Dict[State, Edge] = {}
        best: Dict[int, State] = {self.source: start}
        settled = set()

        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            vertex, line, transfers = state
            cost, dist, _ = info[state]

            for edge in self.graph.adj(vertex):
                is_transfer = line is not None and line != edge.line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_state: State = (
                    edge.dest,
                    edge.line,
                    new_transfers if track_transfers else 0,
                )
                if new_state in settled:
                    continue

                new_cost = cost + self._edge_cost(edge, is_transfer)
                old = info.get(new_state)
                if old is None or new_cost < old[0]:
                    info[new_state] = (new_cost, dist + edge.weight, new_transfers)
                    prev[new_state] = state
                    edge_to[new_state] = edge
                    pq.insert(new_cost, new_state)

                    current = best.get(edge.dest)
                    if current is None or new_cost < info[current][0]:
                        best[edge.dest] = new_state

        self._info = info
        self._prev_state = prev
        self._edge_to = edge_to
        self._best_state = best

        for vertex, state in best.items():
            _, dist, transfers = info[state]
            self.dist_to[vertex] = dist
            self.distance_to_m[vertex] = dist
            self.transfers_to[vertex] = transfers

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best_state

    def distance_to(self, target: int) -> float:
        """Return the actual distance in meters, or ``math.inf`` if unreachable."""
        if target not in self.distance_to_m:
            return math.inf
        return float(self.distance_to_m[target])

    def get_transfer_count(self, target: int) -> int:
        """Return the number of transfers on the path, or -1 if unreachable."""
        return self.transfers_to.get(target, -1)

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Backtrack the optimal path to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list
            of station numbers from source to target and ``edges`` the ordered
            list of traversed edges (``len(edges) == len(stations) - 1``).
            Both lists are empty if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []

        stations: List[int] = []
        edges: List[Edge] = []
        state: Optional[State] = self._best_state[target]
        while state is not None:
            stations.append(state[0])
            parent = self._prev_state.get(state)
            if parent is None:
                break
            edges.append(self._edge_to[state])
            state = parent

        stations.reverse()
        edges.reverse()
        return stations, edges
