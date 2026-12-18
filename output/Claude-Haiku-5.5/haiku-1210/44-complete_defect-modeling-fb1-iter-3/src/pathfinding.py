"""Path calculation for the subway network.

Dijkstra's algorithm is run over labeled states ``(station, line, transfers)``
so that transfer counts, maximum transfer limits and line preferences can be
handled exactly. A binary-heap priority queue (``MinPQ``) keeps the running
time within O((V+E) log V) for the distance-only modes.

Modes:
    shortest_distance: minimize total distance in meters.
    least_transfer:    minimize the number of transfers, then distance.
    comprehensive:     minimize distance plus a penalty per transfer.
"""

from __future__ import annotations

import heapq
import itertools
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 800.0
# Equivalent distance (meters) added per ride on a non-preferred line.
LINE_PREFERENCE_PENALTY_M = 1500.0


class NoPathError(Exception):
    """Raised when no path satisfying the constraints exists."""


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items are stored as ``(key, counter, value)`` so that values never need to
    be compared and ties are broken by insertion order.

    Method names follow the conventional priority-queue API, with aliases:
    ``insert``/``put``, ``del_min``/``delete_min``, ``min``/``min_key``,
    ``is_empty``, ``size``/``__len__``.
    """

    def __init__(self) -> None:
        self._heap: List[tuple] = []
        self._counter = itertools.count()

    def insert(self, key, value) -> None:
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def put(self, key, value) -> None:
        """Alias of ``insert``."""
        self.insert(key, value)

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def delete_min(self):
        """Alias of ``del_min``."""
        return self.del_min()

    def min(self):
        """Return ``(key, value)`` with the smallest key without removing it."""
        key, _, value = self._heap[0]
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def size(self) -> int:
        """Return the number of items in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger. Rides on other lines
            receive a penalty; an empty list means no preference.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(
                f"Unknown mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode: str = mode
        self.max_transfers: Optional[int] = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


@dataclass(eq=False)
class _Label:
    """A search label: a way of reaching ``node`` while riding ``line``."""

    node: int
    line: Optional[str]
    distance: float          # actual distance traveled, in meters
    extra: float             # accumulated soft penalties (line preference), meters
    transfers: int
    key: tuple               # priority used by the priority queue
    parent: Optional["_Label"]
    edge: Optional[Edge]

    @property
    def cost(self) -> float:
        """Distance plus penalties, used for dominance checks."""
        return self.distance + self.extra

    @property
    def state(self) -> Tuple[int, Optional[str]]:
        """State key: station and the line used to arrive at it."""
        return (self.node, self.line)


def _is_dominated(front: List[_Label], label: _Label) -> bool:
    """Return True if a settled label is at least as good in cost and transfers."""
    for other in front:
        if other.cost <= label.cost and other.transfers <= label.transfers:
            return True
    return False


class ShortestPath:
    """Dijkstra-based optimal path search from a single source station.

    Args:
        graph: The weighted subway graph.
        source: Station number of the starting station.
        config: Query configuration. Defaults to ``PathfindingConfig()``.

    Attributes:
        dist_to: Mapping from every station number to the travelled distance
            (meters) of its optimal path. Unreachable stations map to ``math.inf``.
    """

    def __init__(
        self,
        graph: Graph,
        source: int,
        config: Optional[PathfindingConfig] = None,
    ) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {v: math.inf for v in graph.vertices()}
        self._final: Dict[int, _Label] = {}
        self._run()

    def _key(self, cost: float, transfers: int) -> tuple:
        """Build the priority key for a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), cost)
        if mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_M * transfers,)
        return (cost,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over labeled states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = _Label(
            node=self.source,
            line=None,
            distance=0.0,
            extra=0.0,
            transfers=0,
            key=self._key(0.0, 0),
            parent=None,
            edge=None,
        )
        pq = MinPQ()
        pq.insert(start.key, start)
        settled: Dict[Tuple[int, Optional[str]], List[_Label]] = {}

        while not pq.is_empty():
            _, label = pq.del_min()
            front = settled.setdefault(label.state, [])
            if _is_dominated(front, label):
                continue
            front.append(label)

            # The first label popped for a station has the best priority there.
            if label.node not in self._final:
                self._final[label.node] = label
                self.dist_to[label.node] = label.distance

            for edge in self._graph.adjacent(label.node):
                transfers = label.transfers
                if label.line is not None and edge.line != label.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue

                extra = label.extra
                if preferred and edge.line not in preferred:
                    extra += LINE_PREFERENCE_PENALTY_M

                step = label.distance + edge.distance
                cost = step + extra
                child = _Label(
                    node=edge.dest,
                    line=edge.line,
                    distance=step,
                    extra=extra,
                    transfers=transfers,
                    key=self._key(cost, transfers),
                    parent=label,
                    edge=edge,
                )
                if _is_dominated(settled.get(child.state, []), child):
                    continue
                pq.insert(child.key, child)

    def has_path_to(self, target: int) -> bool:
        """Return True if the target can be reached under the constraints."""
        return target in self._final

    def _final_label(self, target: int) -> _Label:
        """Return the optimal label for the target station.

        Raises:
            NoPathError: If the target is unreachable under the constraints.
        """
        if target not in self._final:
            raise NoPathError(
                "No route found between the stations under the current constraints"
            )
        return self._final[target]

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the optimal path from the source to the target.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list of
            station numbers (starting with the source) and ``edges`` the ordered
            list of traversed edges. For ``target == source`` the edge list is empty.

        Raises:
            NoPathError: If the target is unreachable under the constraints.
        """
        label = self._final_label(target)
        edges: List[Edge] = []
        current = label
        while current.parent is not None:
            edges.append(current.edge)
            current = current.parent
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the optimal path to the target.

        Raises:
            NoPathError: If the target is unreachable under the constraints.
        """
        return self._final_label(target).transfers
