"""Shortest-path computation for the subway network.

The search is Dijkstra's algorithm run over states ``(station, arrival line,
transfers so far)``. This lets the search count line changes exactly, so the
transfer limit, the least-transfer mode and the comprehensive mode can be
handled without approximation.
"""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field
from typing import Any, Optional

from src.models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost (in meters) added for every line change in comprehensive mode.
TRANSFER_PENALTY_METERS = 1500.0
# Cost added for every line change in least_transfer mode; dominates distance.
LEAST_TRANSFER_WEIGHT = 1e9
# Multiplier applied to edges that are not on a preferred line.
NON_PREFERRED_LINE_FACTOR = 1.2
# Upper bound on transfers explored when no maximum is configured. It keeps
# the search finite; no practical route needs more line changes than this.
HARD_TRANSFER_CAP = 12


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal priority are returned in insertion order; items themselves
    are never compared.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, Any]] = []
        self._counter = itertools.count()

    def insert(self, priority: float, item: Any) -> None:
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def delete_min(self) -> tuple[float, Any]:
        """Remove and return ``(priority, item)`` with the smallest priority.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self) -> float:
        """Return the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of queued items."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


@dataclass
class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of line changes, or None for no limit.
        preferred_lines: Lines preferred by the passenger. Edges on other lines
            are charged a small surcharge.
    """

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {VALID_MODES}")
        if self.max_transfers is not None and self.max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.preferred_lines = list(self.preferred_lines or [])


@dataclass
class _State:
    """Search state bookkeeping for one (station, line, transfers) triple."""

    node: int
    line: Optional[str]
    transfers: int
    cost: float
    distance: float
    prev: Optional[tuple]
    edge: Optional[Edge]


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Attributes:
        dist_to: Maps each reachable station number to the actual travelled
            distance in meters along its optimal path.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self._preferred = set(self.config.preferred_lines)
        self._states: dict[tuple, _State] = {}
        self._best: dict[int, tuple] = {}
        self.dist_to: dict[int, float] = {}
        self._search()

    # ------------------------------------------------------------------ #
    # Cost model
    # ------------------------------------------------------------------ #
    def _edge_cost(self, edge: Edge, is_transfer: bool) -> float:
        """Return the search cost of traversing ``edge`` in the configured mode."""
        factor = 1.0
        if self._preferred and edge.line not in self._preferred:
            factor = NON_PREFERRED_LINE_FACTOR
        distance_cost = edge.weight * factor

        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return distance_cost + (LEAST_TRANSFER_WEIGHT if is_transfer else 0.0)
        if mode == MODE_COMPREHENSIVE:
            return distance_cost + (TRANSFER_PENALTY_METERS if is_transfer else 0.0)
        return distance_cost

    # ------------------------------------------------------------------ #
    # Search
    # ------------------------------------------------------------------ #
    def _search(self) -> None:
        """Run Dijkstra's algorithm with a priority queue over search states."""
        cap = self.config.max_transfers
        if cap is None:
            cap = HARD_TRANSFER_CAP

        start_key = (self.source, None, 0)
        self._states[start_key] = _State(self.source, None, 0, 0.0, 0.0, None, None)

        pq = MinPQ()
        pq.insert(0.0, start_key)
        settled: set[tuple] = set()

        while not pq.is_empty():
            cost, key = pq.delete_min()
            if key in settled:
                continue
            settled.add(key)
            state = self._states[key]
            if cost > state.cost:
                continue  # stale entry

            for edge in self.graph.adjacent(state.node):
                is_transfer = state.line is not None and edge.line != state.line
                transfers = state.transfers + (1 if is_transfer else 0)
                if transfers > cap:
                    continue
                new_cost = state.cost + self._edge_cost(edge, is_transfer)
                new_key = (edge.dest, edge.line, transfers)
                if new_key in settled:
                    continue
                existing = self._states.get(new_key)
                if existing is None or new_cost < existing.cost:
                    self._states[new_key] = _State(
                        node=edge.dest,
                        line=edge.line,
                        transfers=transfers,
                        cost=new_cost,
                        distance=state.distance + edge.distance,
                        prev=key,
                        edge=edge,
                    )
                    pq.insert(new_cost, new_key)

        # Pick the cheapest state for every reachable station.
        for key, state in self._states.items():
            current = self._best.get(state.node)
            if current is None or state.cost < self._states[current].cost:
                self._best[state.node] = key
        self.dist_to = {node: self._states[key].distance for node, key in self._best.items()}

    # ------------------------------------------------------------------ #
    # Public queries
    # ------------------------------------------------------------------ #
    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Reconstruct the optimal path from the source to ``target``.

        Returns:
            ``(stations, edges)`` where ``stations`` is the ordered list of
            station numbers from source to target and ``edges`` the traversed
            edges. Unreachable targets yield ``([], [])``.
        """
        key = self._best.get(target)
        if key is None:
            return [], []
        nodes: list[int] = []
        edges: list[Edge] = []
        while key is not None:
            state = self._states[key]
            nodes.append(state.node)
            if state.edge is not None:
                edges.append(state.edge)
            key = state.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the optimal path to ``target``.

        Unreachable targets return 0; use ``has_path`` to distinguish.
        """
        key = self._best.get(target)
        if key is None:
            return 0
        return self._states[key].transfers
