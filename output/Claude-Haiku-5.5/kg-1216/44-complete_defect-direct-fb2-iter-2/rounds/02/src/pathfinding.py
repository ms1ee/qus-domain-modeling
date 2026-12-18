"""Shortest-path computation over the subway graph.

The search runs Dijkstra's algorithm over states ``(station, arrival_line)``, which allows
transfer counting, maximum-transfer limits and line preferences to be handled exactly.
The priority queue is a binary heap (``heapq``), giving O((V+E) log V) behaviour.
"""
from __future__ import annotations

import heapq
import itertools
import math
from typing import Any, Optional

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 500


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer`` or ``comprehensive``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers; edges on other lines are penalised
            only as a secondary criterion.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines) if preferred_lines else []

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Min-priority queue implemented on top of a binary heap.

    Items are stored as ``(key, counter, value)`` triples so that values never need
    to be comparable and ties are broken by insertion order.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[Any, int, Any]] = []
        self._counter = itertools.count()

    def insert(self, key: Any, value: Any) -> None:
        """Add ``value`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self) -> tuple[Any, Any]:
        """Remove and return the ``(key, value)`` pair with the smallest key."""
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min(self) -> tuple[Any, Any]:
        """Return the ``(key, value)`` pair with the smallest key without removing it."""
        key, _, value = self._heap[0]
        return key, value

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def size(self) -> int:
        """Number of items in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        graph: The graph searched.
        source: Station number where the search starts.
        config: The PathfindingConfig applied to the search.
        dist_to: Mapping from reachable station number to its total distance in meters
            along the best path found for the configured mode.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {}
        # state -> (distance_m, transfers, non_preferred_edges)
        self._cost: dict[tuple, tuple[int, int, int]] = {}
        # state -> (previous_state, edge used)
        self._edge_to: dict[tuple, tuple[tuple, Edge]] = {}
        # station number -> best state reaching it
        self._best_state: dict[int, tuple] = {}
        self._run()

    # ------------------------------------------------------------- internals
    def _priority(self, cost: tuple[int, int, int]) -> tuple:
        """Map an accumulated cost vector to the lexicographic key of the configured mode.

        All keys are non-decreasing when an edge is appended, so Dijkstra remains correct.
        """
        distance, transfers, non_pref = cost
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance, non_pref)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_M * transfers, non_pref, transfers)
        return (distance, non_pref, transfers)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, arrival line) states."""
        start = (self.source, None)
        self._cost[start] = (0, 0, 0)
        pq = MinPQ()
        pq.insert(self._priority((0, 0, 0)), start)

        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        settled: set[tuple] = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line_in = state
            distance, transfers, non_pref = self._cost[state]

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                transfer = 1 if (line_in is not None and line_in != edge.line) else 0
                new_transfers = transfers + transfer
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                penalty = 1 if (preferred and edge.line not in preferred) else 0
                new_cost = (distance + edge.weight, new_transfers, non_pref + penalty)
                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue
                old_cost = self._cost.get(next_state)
                if old_cost is not None and self._priority(old_cost) <= self._priority(new_cost):
                    continue
                self._cost[next_state] = new_cost
                self._edge_to[next_state] = (state, edge)
                pq.insert(self._priority(new_cost), next_state)

        # Pick the best arrival state for every reached station.
        for state, cost in self._cost.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or self._priority(cost) < self._priority(self._cost[current]):
                self._best_state[node] = state

        self.dist_to = {node: self._cost[state][0] for node, state in self._best_state.items()}

    # ---------------------------------------------------------------- queries
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def distance_to(self, target: int) -> float:
        """Return the path distance in meters, or ``math.inf`` if unreachable."""
        return self.dist_to.get(target, math.inf)

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Backtrack the optimal path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list of station
            numbers from source to target and ``edges`` the traversed edges in the same order.
            Both lists are empty if the target is unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        if target == self.source:
            return [self.source], []

        start = (self.source, None)
        state = self._best_state[target]
        nodes = [target]
        edges: list[Edge] = []
        while state != start:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(previous[0])
            state = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes along the optimal path to ``target``.

        Returns 0 if the target is unreachable.
        """
        if not self.has_path_to(target):
            return 0
        return self._cost[self._best_state[target]][1]
