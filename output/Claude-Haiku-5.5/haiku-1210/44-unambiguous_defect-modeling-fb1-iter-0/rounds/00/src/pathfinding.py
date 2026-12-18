"""Shortest path computation with Dijkstra's algorithm over a binary-heap priority queue.

The search runs on states (station, arriving line[, transfers]) so that line changes
can be counted and constrained. Three query modes are supported:
    shortest_distance : minimise total real distance
    least_transfer    : minimise number of transfers first, then distance
    comprehensive     : minimise distance plus a fixed penalty per transfer
"""

from __future__ import annotations

import math
from typing import Optional

from errors import PathCalculationError
from models import Edge, Graph

# Cost added per transfer in least_transfer mode (dominates any realistic distance).
LEAST_TRANSFER_WEIGHT = 1.0e9
# Distance-equivalent penalty per transfer in comprehensive mode (meters).
COMPREHENSIVE_TRANSFER_PENALTY = 1000.0
# Multiplier applied to edges outside the preferred lines.
NON_PREFERRED_LINE_FACTOR = 1.2


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of 'shortest_distance', 'least_transfer', 'comprehensive'.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: Lines favoured by the search (others are penalised).
    """

    VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

    def __init__(
        self,
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        if mode not in self.VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {self.VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Minimum priority queue implemented as a binary heap of (priority, item) pairs."""

    def __init__(self) -> None:
        self.heap: list[tuple[float, int]] = []

    @property
    def size(self) -> int:
        """Number of entries currently in the queue."""
        return len(self.heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no entries."""
        return not self.heap

    def insert(self, priority: float, item: int) -> None:
        """Insert an item with the given priority (O(log n))."""
        self.heap.append((priority, item))
        self._swim(len(self.heap) - 1)

    def peek(self) -> tuple[float, int]:
        """Return the smallest (priority, item) pair without removing it."""
        if not self.heap:
            raise IndexError("peek from empty priority queue")
        return self.heap[0]

    def del_min(self) -> tuple[float, int]:
        """Remove and return the smallest (priority, item) pair (O(log n))."""
        if not self.heap:
            raise IndexError("del_min from empty priority queue")
        top = self.heap[0]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._sink(0)
        return top

    def _swim(self, index: int) -> None:
        heap = self.heap
        while index > 0:
            parent = (index - 1) // 2
            if heap[index] < heap[parent]:
                heap[index], heap[parent] = heap[parent], heap[index]
                index = parent
            else:
                break

    def _sink(self, index: int) -> None:
        heap = self.heap
        count = len(heap)
        while True:
            left = 2 * index + 1
            if left >= count:
                break
            smallest = left
            right = left + 1
            if right < count and heap[right] < heap[left]:
                smallest = right
            if heap[smallest] < heap[index]:
                heap[index], heap[smallest] = heap[smallest], heap[index]
                index = smallest
            else:
                break


def _transfer_cost_for(mode: str) -> float:
    """Return the extra cost charged for each transfer in the given mode."""
    if mode == "least_transfer":
        return LEAST_TRANSFER_WEIGHT
    if mode == "comprehensive":
        return COMPREHENSIVE_TRANSFER_PENALTY
    return 0.0


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Attributes:
        graph: The graph being searched.
        source: Station number of the starting station.
        config: The PathfindingConfig used for the search.
        dist_to: Best search cost to each reachable station (mode-dependent units).
        edge_to: Edge used to reach each reachable station on its best route.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise PathCalculationError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {}
        self.edge_to: dict[int, Optional[Edge]] = {}

        self._limit_transfers = self.config.max_transfers is not None
        self._transfer_cost = _transfer_cost_for(self.config.mode)
        self._state_index: dict[tuple, int] = {}
        self._state_node: list[int] = []
        self._state_line: list[Optional[str]] = []
        self._state_cost: list[float] = []
        self._state_dist: list[float] = []
        self._state_transfers: list[int] = []
        self._state_prev: list[Optional[tuple[int, Edge]]] = []
        self._best_state: dict[int, int] = {}

        try:
            self._run()
            self._collect_best_states()
        except PathCalculationError:
            raise
        except Exception as exc:  # pragma: no cover - defensive wrapping
            raise PathCalculationError(f"Path search failed: {exc}") from exc

    def _state_key(self, node: int, line: Optional[str], transfers: int) -> tuple:
        if self._limit_transfers:
            return (node, line, transfers)
        return (node, line)

    def _new_state(
        self,
        node: int,
        line: Optional[str],
        cost: float,
        dist: float,
        transfers: int,
        prev: Optional[tuple[int, Edge]],
    ) -> int:
        sid = len(self._state_node)
        self._state_node.append(node)
        self._state_line.append(line)
        self._state_cost.append(cost)
        self._state_dist.append(dist)
        self._state_transfers.append(transfers)
        self._state_prev.append(prev)
        self._state_index[self._state_key(node, line, transfers)] = sid
        return sid

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the state graph."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers
        transfer_cost = self._transfer_cost

        start = self._new_state(self.source, None, 0.0, 0.0, 0, None)
        pq = MinPQ()
        pq.insert(0.0, start)

        while not pq.is_empty():
            cost, sid = pq.del_min()
            if cost > self._state_cost[sid]:
                continue  # stale queue entry
            node = self._state_node[sid]
            line = self._state_line[sid]
            transfers = self._state_transfers[sid]
            dist = self._state_dist[sid]

            for edge in self.graph.adjacent(node):
                new_transfers = transfers
                extra = 0.0
                if line is not None and edge.line != line:
                    new_transfers += 1
                    if max_transfers is not None and new_transfers > max_transfers:
                        continue
                    extra += transfer_cost

                step = edge.weight
                if preferred and edge.line not in preferred:
                    step *= NON_PREFERRED_LINE_FACTOR

                new_cost = cost + step + extra
                new_dist = dist + edge.weight
                key = self._state_key(edge.dest, edge.line, new_transfers)
                existing = self._state_index.get(key)
                if existing is None:
                    nsid = self._new_state(
                        edge.dest, edge.line, new_cost, new_dist, new_transfers, (sid, edge)
                    )
                    pq.insert(new_cost, nsid)
                elif new_cost < self._state_cost[existing]:
                    self._state_cost[existing] = new_cost
                    self._state_dist[existing] = new_dist
                    self._state_transfers[existing] = new_transfers
                    self._state_prev[existing] = (sid, edge)
                    pq.insert(new_cost, existing)

    def _collect_best_states(self) -> None:
        """Choose the best search state for every reachable station."""
        for sid, node in enumerate(self._state_node):
            current = self._best_state.get(node)
            if current is None or self._state_rank(sid) < self._state_rank(current):
                self._best_state[node] = sid
        for node, sid in self._best_state.items():
            self.dist_to[node] = self._state_cost[sid]
            prev = self._state_prev[sid]
            self.edge_to[node] = prev[1] if prev is not None else None

    def _state_rank(self, sid: int) -> tuple:
        return (self._state_cost[sid], self._state_transfers[sid], self._state_dist[sid])

    def has_path_to(self, target: int) -> bool:
        """Return True if the target station is reachable within the constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station numbers and edges of the best route to the target.

        Returns:
            (stations, edges): stations start with the source and end with the target;
            edges are in travel order. Both lists are empty if the target is unreachable.
        """
        sid = self._best_state.get(target)
        if sid is None:
            return [], []
        nodes: list[int] = []
        edges: list[Edge] = []
        while True:
            nodes.append(self._state_node[sid])
            prev = self._state_prev[sid]
            if prev is None:
                break
            prev_sid, edge = prev
            edges.append(edge)
            sid = prev_sid
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best route to the target (0 if unreachable)."""
        sid = self._best_state.get(target)
        if sid is None:
            return 0
        return self._state_transfers[sid]

    def distance_to(self, target: int) -> float:
        """Return the real distance in meters of the best route to the target.

        Returns math.inf if the target is unreachable.
        """
        sid = self._best_state.get(target)
        if sid is None:
            return math.inf
        return self._state_dist[sid]
