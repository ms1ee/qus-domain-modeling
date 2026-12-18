"""Path calculation: Dijkstra's shortest path with a binary-heap priority queue.

The search runs over labelled states ``(station, arriving line, transfer count)``
so that the transfer limit and the line-change (transfer) logic can be applied
exactly. Costs depend on the query mode:

* ``shortest_distance``: total travelled meters.
* ``least_transfer``: transfers first, meters second.
* ``comprehensive``: meters plus a fixed penalty per transfer.

A line preference adds a penalty to every edge that is not on a preferred line.
"""

import heapq
import itertools
from dataclasses import dataclass
from typing import Any, Optional

from fare_calculator import calculate_estimated_time
from models import Edge, Graph, Route, Segment, Transfer

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meter equivalents) of one transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 500.0
# Dominance weight of one transfer over any distance in least_transfer mode.
LEAST_TRANSFER_WEIGHT = 1e9
# Extra cost (meter equivalents) of an edge not on a preferred line.
PREFERENCE_PENALTY_METERS = 1000.0


class MinPQ:
    """Minimum priority queue implemented on top of a binary heap (heapq).

    Items with equal priority are dequeued in insertion order.
    """

    def __init__(self) -> None:
        self.heap: list[tuple[float, int, Any]] = []
        self._counter = itertools.count()

    def insert(self, item: Any, priority: float) -> None:
        """Insert an item with the given priority (O(log n))."""
        heapq.heappush(self.heap, (priority, next(self._counter), item))

    def del_min(self) -> Any:
        """Remove and return the item with the smallest priority (O(log n))."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return heapq.heappop(self.heap)[2]

    def min_priority(self) -> float:
        """Return the smallest priority without removing it."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        return self.heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self.heap

    def __len__(self) -> int:
        return len(self.heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: Line names preferred by the passenger (may be empty).
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE, max_transfers: Optional[int] = None,
                 preferred_lines=None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if not isinstance(max_transfers, int) or isinstance(max_transfers, bool) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines or [])


@dataclass
class _Label:
    """Best known information for one search state."""

    cost: float
    meters: float
    penalty: float
    transfers: int
    prev: Optional[tuple]
    edge: Optional[Edge]


class ShortestPath:
    """Dijkstra-based optimal path computation from one source station.

    After construction the following attributes are available:
        dist_to: station number -> travelled distance in meters of the best label.
        edge_to: station number -> internal state of the best label.
    """

    def __init__(self, graph: Graph, source: str, config: Optional[PathfindingConfig] = None) -> None:
        if source not in graph.adjacency_list:
            raise ValueError(f"unknown source station number '{source}'")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: dict[str, float] = {}
        self.edge_to: dict[str, tuple] = {}
        self._label: dict[tuple, _Label] = {}
        self._best: dict[str, tuple] = {}
        self._run()

    # ----- cost model -------------------------------------------------------
    def _cost(self, meters: float, transfers: int, penalty: float) -> float:
        """Return the search cost of a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return transfers * LEAST_TRANSFER_WEIGHT + meters + penalty
        if mode == MODE_COMPREHENSIVE:
            return meters + transfers * TRANSFER_PENALTY_METERS + penalty
        return meters + penalty

    def _preference_penalty(self, edge: Edge) -> float:
        """Return the penalty of an edge according to the line preference."""
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            return PREFERENCE_PENALTY_METERS
        return 0.0

    def _transfer_limit(self) -> int:
        """Return the effective transfer limit used to bound the search."""
        lines = set()
        for edges in self.graph.adjacency_list.values():
            for edge in edges:
                lines.add(edge.line)
        default_cap = len(lines) + 1
        if self.config.max_transfers is None:
            return default_cap
        return min(self.config.max_transfers, default_cap)

    # ----- search -----------------------------------------------------------
    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the labelled state space."""
        limit = self._transfer_limit()
        start = (self.source, None, 0)
        self._label[start] = _Label(0.0, 0.0, 0.0, 0, None, None)

        pq = MinPQ()
        pq.insert(start, 0.0)
        settled: set[tuple] = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._label[state]
            node, line_in, _ = state

            for edge in self.graph.neighbors(node):
                transfers = label.transfers
                if line_in is not None and edge.line != line_in:
                    transfers += 1  # line change at this station = transfer
                if transfers > limit:
                    continue
                meters = label.meters + edge.distance
                penalty = label.penalty + self._preference_penalty(edge)
                cost = self._cost(meters, transfers, penalty)
                nxt = (edge.dest, edge.line, transfers)
                if nxt in settled:
                    continue
                old = self._label.get(nxt)
                if old is None or cost < old.cost:
                    self._label[nxt] = _Label(cost, meters, penalty, transfers, state, edge)
                    pq.insert(nxt, cost)

        # Choose the best label for each station (lowest cost, then fewest transfers).
        best: dict[str, tuple] = {}
        for state, label in self._label.items():
            node = state[0]
            current = best.get(node)
            if current is None:
                best[node] = state
                continue
            cur_label = self._label[current]
            if (label.cost, label.transfers) < (cur_label.cost, cur_label.transfers):
                best[node] = state
        self._best = best
        self.dist_to = {node: self._label[state].meters for node, state in best.items()}
        self.edge_to = dict(best)

    # ----- results ----------------------------------------------------------
    def path_with_edges(self, target: str) -> tuple[list, list]:
        """Return ``(station_numbers, edges)`` of the optimal path to ``target``.

        Returns ``([], [])`` if the target is unreachable under the constraints.
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        nodes: list[str] = []
        edges: list[Edge] = []
        current: Optional[tuple] = state
        while current is not None:
            label = self._label[current]
            nodes.append(current[0])
            if label.edge is not None:
                edges.append(label.edge)
            current = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of transfers on the optimal path to ``target`` (0 if unreachable)."""
        state = self._best.get(target)
        if state is None:
            return 0
        return self._label[state].transfers


def _build_segments(names: list[str], edges: list[Edge]) -> list[Segment]:
    """Group consecutive edges of the same line into segments."""
    if not edges:
        return []
    segments: list[Segment] = []
    current_line = edges[0].line
    start_idx = 0
    for idx, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(Segment(current_line, names[start_idx], names[idx],
                                    names[start_idx:idx + 1]))
            current_line = edge.line
            start_idx = idx
    segments.append(Segment(current_line, names[start_idx], names[-1], names[start_idx:]))
    return segments


def find_route(graph: Graph, start_name: str, end_name: str,
               config: Optional[PathfindingConfig] = None) -> Optional[Route]:
    """Compute the optimal route between two station names.

    Returns:
        A ``Route`` describing the path, or None if no route satisfies the
        constraints.

    Raises:
        KeyError: If a station name is unknown.
        ValueError: If the configuration is invalid.
    """
    config = config or PathfindingConfig()
    source = graph.number_of(start_name)
    target = graph.number_of(end_name)

    search = ShortestPath(graph, source, config)
    numbers, edges = search.path_with_edges(target)
    if not numbers:
        return None

    names = [graph.name_of(number) for number in numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target)
    segments = _build_segments(names, edges)

    transfers = [
        Transfer(prev.end_station, [prev.line, nxt.line])
        for prev, nxt in zip(segments, segments[1:])
    ]

    involved: list[str] = []
    for segment in segments:
        if segment.line not in involved:
            involved.append(segment.line)

    return Route(
        station_sequence=names,
        total_distance_meters=float(total_distance),
        transfer_count=transfer_count,
        estimated_time_minutes=calculate_estimated_time(total_distance, transfer_count),
        involved_lines=involved,
        segments=segments,
        transfers=transfers,
    )
