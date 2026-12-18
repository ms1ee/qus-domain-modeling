"""Path computation: Dijkstra's shortest-path algorithm over the subway graph.

Three query modes are supported:
  * ``shortest_distance`` - minimise total travelled distance.
  * ``least_transfer``    - minimise the number of line changes (distance breaks ties).
  * ``comprehensive``     - composite score: distance plus a time-equivalent penalty per transfer.

The search runs over states ``(station, arriving_line)`` so that a line change
is detected exactly, which makes transfer counting and transfer-based costs
correct. ``dist_to`` always reports the actual travelled distance in meters.

This module does not import ``models`` at runtime (only for type checking), so
it can be imported regardless of how the ``src`` directory is put on the path.
"""
from __future__ import annotations

import heapq
import itertools
import math
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:  # pragma: no cover - annotations only
    from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Estimated-time model: ~1.5 min per km and ~5 min per transfer.
# One transfer therefore equals 5 / 1.5 km of travel in the composite score.
TRANSFER_PENALTY_METERS = 5.0 / 1.5 * 1000.0
# Dominates any realistic distance so that transfers are minimised first.
LEAST_TRANSFER_WEIGHT = 1.0e9
# Penalty per edge that is not on a preferred line. Large enough that
# preferred lines are used whenever a route on them exists.
PREFERENCE_PENALTY_METERS = 100000.0


class PathfindingConfig:
    """Configuration for path queries.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the user (empty list means no preference).
            A single string such as ``"Line 1"`` is treated as one line name.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines=None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = self._normalize_lines(preferred_lines)

    @staticmethod
    def _normalize_lines(preferred_lines) -> list[str]:
        """Convert the preference argument into a list of line names."""
        if not preferred_lines:
            return []
        if isinstance(preferred_lines, str):
            return [preferred_lines]
        return [str(line) for line in preferred_lines]

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """Binary-heap min priority queue used by Dijkstra's algorithm.

    Items with equal keys are returned in insertion order.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, object]] = []
        self._seq = itertools.count()

    def insert(self, key: float, item: object) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._seq), item))

    def del_min(self) -> tuple[float, object]:
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self) -> float:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


# A search state: (station number, line of the edge used to arrive there).
# The source state uses None as its line.
State = tuple


class ShortestPath:
    """Single-source shortest paths computed with Dijkstra's algorithm.

    Args:
        graph: The subway graph.
        source: Station number of the origin.
        config: Path query configuration (defaults to shortest distance).

    Attributes:
        dist_to: Actual travelled distance in meters from the source to each
            reachable station along the chosen path.
    """

    def __init__(self, graph: "Graph", source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {source: 0.0}
        self._start: State = (source, None)
        self._cost: dict[State, float] = {}
        self._distance: dict[State, float] = {}
        self._transfers: dict[State, int] = {}
        self._parent: dict[State, tuple[State, "Edge"]] = {}
        self._best_state: dict[int, State] = {}
        self._run()

    # ----- algorithm --------------------------------------------------------
    def _edge_cost(self, edge: "Edge", is_transfer: bool) -> float:
        """Return the mode-dependent search cost of traversing an edge."""
        cost = edge.distance
        if is_transfer:
            if self.config.mode == MODE_LEAST_TRANSFER:
                cost += LEAST_TRANSFER_WEIGHT
            elif self.config.mode == MODE_COMPREHENSIVE:
                cost += TRANSFER_PENALTY_METERS
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            cost += PREFERENCE_PENALTY_METERS
        return cost

    def _run(self) -> None:
        """Run Dijkstra's algorithm over (station, line) states with a binary heap."""
        start = self._start
        max_transfers = self.config.max_transfers
        self._cost[start] = 0.0
        self._distance[start] = 0.0
        self._transfers[start] = 0
        self._best_state[self.source] = start
        best_cost: dict[int, float] = {self.source: 0.0}

        pq = MinPQ()
        pq.insert(0.0, start)
        settled: set[State] = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled:
                continue  # stale heap entry
            settled.add(state)
            node, line = state
            for edge in self.graph.adjacent(node):
                is_transfer = line is not None and line != edge.line
                transfers = self._transfers[state] + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state: State = (edge.dest, edge.line)
                if next_state in settled:
                    continue
                new_cost = cost + self._edge_cost(edge, is_transfer)
                if new_cost < self._cost.get(next_state, math.inf):
                    self._cost[next_state] = new_cost
                    self._distance[next_state] = self._distance[state] + edge.distance
                    self._transfers[next_state] = transfers
                    self._parent[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)
                    if new_cost < best_cost.get(edge.dest, math.inf):
                        best_cost[edge.dest] = new_cost
                        self._best_state[edge.dest] = next_state
                        self.dist_to[edge.dest] = self._distance[next_state]

    # ----- results ----------------------------------------------------------
    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> tuple[list[int], list["Edge"]]:
        """Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` lists station numbers
            from source to target and ``edges`` lists the edges used in order.
            Both are empty lists if the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        edges: list = []
        while state in self._parent:
            parent_state, edge = self._parent[state]
            edges.append(edge)
            state = parent_state
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target``."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._transfers.get(state, 0)

    def real_distance(self, target: int) -> float:
        """Return the actual travelled distance (meters) to ``target``."""
        return self.dist_to.get(target, 0.0)
