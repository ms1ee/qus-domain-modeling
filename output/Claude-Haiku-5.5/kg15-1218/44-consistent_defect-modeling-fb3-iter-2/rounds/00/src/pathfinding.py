"""Path computation: Dijkstra's shortest-path algorithm over the subway graph.

Three query modes are supported:
  * ``shortest_distance`` - minimise total travelled distance.
  * ``least_transfer``    - minimise the number of line changes (distance breaks ties).
  * ``comprehensive``     - composite score: distance plus a time-equivalent penalty per transfer.

Notes on accuracy: the search runs over station nodes. A transfer is detected
from the line of the edge used to arrive at a station, which is exact for
the path found but the search does not track every (station, line) state.
"""
from __future__ import annotations

import heapq
import itertools
import math
from typing import Optional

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
# Penalty for using an edge that is not on a preferred line.
PREFERENCE_PENALTY_METERS = 1000.0


class PathfindingConfig:
    """Configuration for path queries.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the user (empty list means no preference).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or max_transfers < 0:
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


class ShortestPath:
    """Single-source shortest paths computed with Dijkstra's algorithm.

    Args:
        graph: The subway graph.
        source: Station number of the origin.
        config: Path query configuration (defaults to shortest distance).

    Attributes:
        dist_to: Weighted cost from the source to each reachable station
            (the weight depends on the mode; for shortest_distance it is the
            travelled distance in meters).
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {source: 0.0}
        self._edge_to: dict[int, Edge] = {}
        self._transfer_to: dict[int, int] = {source: 0}
        self._relax_all()

    # ----- algorithm --------------------------------------------------------
    def _edge_cost(self, edge: Edge, is_transfer: bool) -> float:
        """Return the mode-dependent cost of traversing an edge."""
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

    def _relax_all(self) -> None:
        """Run Dijkstra's algorithm using the binary-heap priority queue."""
        pq = MinPQ()
        pq.insert(0.0, self.source)
        settled: set[int] = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            dist, node = pq.del_min()
            if node in settled:
                continue  # stale heap entry
            settled.add(node)

            incoming = self._edge_to.get(node)
            base_transfers = self._transfer_to[node]
            for edge in self.graph.adjacent(node):
                if edge.dest in settled:
                    continue
                is_transfer = incoming is not None and incoming.line != edge.line
                transfers = base_transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                new_dist = dist + self._edge_cost(edge, is_transfer)
                if new_dist < self.dist_to.get(edge.dest, math.inf):
                    self.dist_to[edge.dest] = new_dist
                    self._edge_to[edge.dest] = edge
                    self._transfer_to[edge.dest] = transfers
                    pq.insert(new_dist, edge.dest)

    # ----- results ----------------------------------------------------------
    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self.dist_to

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` lists station numbers
            from source to target and ``edges`` lists the edges used in order.
            Both are empty lists if the target is unreachable.
        """
        if target not in self.dist_to:
            return [], []
        edges: list[Edge] = []
        node = target
        while node != self.source:
            edge = self._edge_to[node]
            edges.append(edge)
            node = edge.source
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, cur in zip(edges, edges[1:]) if prev.line != cur.line)

    def real_distance(self, target: int) -> float:
        """Return the actual travelled distance (meters) to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)
