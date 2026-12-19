"""Shortest-path computation on the subway graph.

Implements Dijkstra's algorithm with a binary-heap priority queue (``MinPQ``).
The search runs over states ``(station, arriving_line, transfers_so_far)`` so
that line changes (transfers) are counted exactly and the maximum transfer
limit can be enforced.

Costs:
  * base cost of an edge is its distance in meters;
  * when line preferences are set, edges on non-preferred lines carry an extra
    soft penalty (``PREFERENCE_PENALTY_METERS``), so preferred lines are chosen
    whenever they are reasonably competitive;
  * ``least_transfer`` minimizes (transfers, cost);
  * ``comprehensive`` minimizes cost plus ``TRANSFER_PENALTY_METERS`` per transfer.
"""

from __future__ import annotations

import heapq
import itertools
from typing import Dict, Hashable, Iterable, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES: Tuple[str, ...] = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent cost (meters) of one transfer, used by the comprehensive mode.
TRANSFER_PENALTY_METERS: float = 800.0
# Extra cost (meters) of each edge that is not on a preferred line.
PREFERENCE_PENALTY_METERS: float = 2000.0
# Transfer cap applied when the user does not specify --max_transfers.
DEFAULT_MAX_TRANSFERS: int = 10

# (station number, line of the edge used to arrive, transfers so far)
State = Tuple[int, Optional[str], int]


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of transfers allowed, or None for no explicit limit.
        preferred_lines: Lines preferred by the passenger (soft preference).
    """

    def __init__(self,
                 mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[Iterable[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode: str = mode
        self.max_transfers: Optional[int] = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal keys are served in insertion order. A monotonically
    increasing sequence number is stored in each heap entry so that the items
    themselves are never compared.
    """

    def __init__(self) -> None:
        self.heap: List[Tuple[Tuple, int, Hashable]] = []
        self._sequence = itertools.count()

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self.heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self.heap

    def insert(self, key: Tuple, item: Hashable) -> None:
        """Insert ``item`` with priority ``key`` in O(log n)."""
        heapq.heappush(self.heap, (key, next(self._sequence), item))

    def min_key(self) -> Tuple:
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        return self.heap[0][0]

    def delete_min(self) -> Tuple[Tuple, Hashable]:
        """Remove and return ``(key, item)`` with the smallest key in O(log n).

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, item = heapq.heappop(self.heap)
        return key, item


class _Label:
    """Best-known label of a search state."""

    __slots__ = ("priority", "cost", "distance", "transfers", "prev", "edge")

    def __init__(self, priority: Tuple, cost: float, distance: float, transfers: int,
                 prev: Optional[State], edge: Optional[Edge]) -> None:
        self.priority = priority      # comparison key (mode dependent)
        self.cost = cost              # accumulated cost including preference penalties
        self.distance = distance      # accumulated real distance in meters
        self.transfers = transfers    # accumulated number of transfers
        self.prev = prev              # predecessor state (None for the source)
        self.edge = edge              # edge used to reach this state


class ShortestPath:
    """Dijkstra-based path computation from one source station.

    After construction the search is complete. Results:
        dist_to: station number -> real travelled distance (meters) of the best
            path found to that station under the configured mode.
        path_with_edges(target): stations and edges of the best path.
        get_transfer_count(target): number of line changes on the best path.
    """

    def __init__(self, graph: Graph, source: int,
                 config: Optional[PathfindingConfig] = None) -> None:
        if isinstance(source, bool) or not isinstance(source, int):
            raise ValueError("source must be a station number")
        self.graph: Graph = graph
        self.source: int = source
        self.config: PathfindingConfig = config if config is not None else PathfindingConfig()
        self.algorithm: str = "Dijkstra"
        self.mode: str = self.config.mode
        self.dist_to: Dict[int, float] = {}
        self._labels: Dict[State, _Label] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _priority(self, cost: float, transfers: int, distance: float) -> Tuple:
        """Compute the comparison key of a label according to the query mode."""
        if self.mode == MODE_SHORTEST_DISTANCE:
            return (cost, distance)
        if self.mode == MODE_LEAST_TRANSFER:
            return (transfers, cost, distance)
        # comprehensive: cost plus a penalty for every transfer
        return (cost + TRANSFER_PENALTY_METERS * transfers, distance)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the state graph."""
        cap = (self.config.max_transfers
               if self.config.max_transfers is not None else DEFAULT_MAX_TRANSFERS)
        preferred = set(self.config.preferred_lines)

        start: State = (self.source, None, 0)
        start_label = _Label(self._priority(0.0, 0, 0.0), 0.0, 0.0, 0, None, None)
        self._labels[start] = start_label

        pq = MinPQ()
        pq.insert(start_label.priority, start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.delete_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            vertex, line_in, transfers_so_far = state

            for edge in self.graph.neighbors(vertex):
                nxt = edge.other(vertex)
                # A transfer happens when the line changes between consecutive edges.
                new_transfers = transfers_so_far + (
                    1 if line_in is not None and line_in != edge.line else 0)
                if new_transfers > cap:
                    continue
                next_state: State = (nxt, edge.line, new_transfers)
                if next_state in settled:
                    continue
                penalty = PREFERENCE_PENALTY_METERS if (
                    preferred and edge.line not in preferred) else 0.0
                new_distance = label.distance + edge.distance
                new_cost = label.cost + edge.distance + penalty
                new_priority = self._priority(new_cost, new_transfers, new_distance)
                existing = self._labels.get(next_state)
                if existing is None or new_priority < existing.priority:
                    self._labels[next_state] = _Label(
                        new_priority, new_cost, new_distance, new_transfers, state, edge)
                    pq.insert(new_priority, next_state)

        # Pick the best state for every station.
        for state, label in self._labels.items():
            vertex = state[0]
            best = self._best_state.get(vertex)
            if best is None or label.priority < self._labels[best].priority:
                self._best_state[vertex] = state
        for vertex, state in self._best_state.items():
            self.dist_to[vertex] = self._labels[state].distance

    def _state_for(self, target: int) -> State:
        """Return the best state of ``target`` or raise PathNotFoundError."""
        if target not in self._best_state:
            source_name = self.graph.name_of(self.source)
            target_name = self.graph.name_of(target)
            raise PathNotFoundError(
                f"No path from '{source_name}' to '{target_name}' under the given constraints")
        return self._best_state[target]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def reachable(self, target: int) -> bool:
        """Return True if ``target`` can be reached under the query constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Backtrack the best path to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the list of
            station numbers from source to target (inclusive) and ``edges`` the
            list of traversed edges (``len(stations) - 1`` items).

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        current = self._state_for(target)
        stations: List[int] = []
        edges: List[Edge] = []
        while True:
            label = self._labels[current]
            stations.append(current[0])
            if label.prev is None:
                break
            edges.append(label.edge)  # type: ignore[arg-type]
            current = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to ``target``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        return self._labels[self._state_for(target)].transfers
