"""Path calculation for the Beijing Subway network.

Implements Dijkstra's algorithm with a heap-based priority queue
(``MinPQ``), giving O((V + E) log V) time complexity. The Dijkstra weight
is the physical distance in meters plus optional penalties:

* a transfer penalty (depends on the query mode), used to favour fewer
  transfers in ``least_transfer`` and ``comprehensive`` modes,
* a penalty for edges that are not on the preferred lines, if any are set.

``max_transfers`` prunes any expansion that would exceed the transfer limit.
"""
from __future__ import annotations

import heapq
import itertools
import math
from typing import Any, Dict, List, Optional, Tuple

from fare_calculator import calculate_estimated_time
from models import Edge, Graph, Route, RouteSegment, SubwayNetwork, Transfer

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meter-equivalents) charged for each transfer, per mode.
TRANSFER_PENALTY_BY_MODE = {
    MODE_SHORTEST_DISTANCE: 0.0,
    MODE_LEAST_TRANSFER: 1_000_000.0,
    MODE_COMPREHENSIVE: 3_000.0,
}
# Extra cost for travelling on a line that is not in the preference list.
NON_PREFERRED_LINE_PENALTY = 2_000.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of ``VALID_MODES``.
        max_transfers: maximum number of transfers allowed, or None for no limit.
        preferred_lines: list of preferred line names (may be empty).
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE,
                 max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode {mode!r}, choose from {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])

    @property
    def transfer_penalty(self) -> float:
        """Penalty added to the Dijkstra weight for every transfer."""
        return TRANSFER_PENALTY_BY_MODE[self.mode]

    def __repr__(self) -> str:
        return (f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
                f"preferred_lines={self.preferred_lines!r})")


class MinPQ:
    """Binary-heap min priority queue (key, value) with FIFO tie-breaking."""

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, Any]] = []
        self._counter = itertools.count()

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def insert(self, key: float, value: Any) -> None:
        """Insert ``value`` with priority ``key`` in O(log n)."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def del_min(self) -> Tuple[float, Any]:
        """Remove and return the (key, value) pair with the smallest key in O(log n)."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, value = heapq.heappop(self._heap)
        return key, value


class ShortestPath:
    """Single-source shortest paths using Dijkstra's algorithm.

    Attributes:
        dist_to: weighted cost from the source to each station number
            (``math.inf`` if unreachable). Includes penalties from the config.
        edge_to: the last edge on the best path to each station number.
    """

    def __init__(self, graph: Graph, source: str, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise KeyError(f"unknown source vertex {source!r}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[str, float] = {v: math.inf for v in graph.vertices()}
        self.edge_to: Dict[str, Optional[Edge]] = {v: None for v in graph.vertices()}
        self._transfers: Dict[str, int] = {v: 0 for v in graph.vertices()}
        self._run()

    def _run(self) -> None:
        """Execute Dijkstra's algorithm from the source vertex."""
        pq = MinPQ()
        self.dist_to[self.source] = 0.0
        pq.insert(0.0, self.source)
        settled = set()
        while not pq.is_empty():
            dist, vertex = pq.del_min()
            if vertex in settled or dist > self.dist_to[vertex]:
                continue  # stale queue entry
            settled.add(vertex)
            for edge in self.graph.adj(vertex):
                self._relax(edge, dist, pq)

    def _relax(self, edge: Edge, dist: float, pq: MinPQ) -> None:
        """Relax one edge leaving a settled vertex."""
        u, w = edge.source, edge.dest
        previous = self.edge_to[u]
        transfers = self._transfers[u]
        cost = dist + edge.weight

        if previous is not None and previous.line != edge.line:
            transfers += 1
            cost += self.config.transfer_penalty
        if self.config.max_transfers is not None and transfers > self.config.max_transfers:
            return
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += NON_PREFERRED_LINE_PENALTY

        if cost < self.dist_to[w]:
            self.dist_to[w] = cost
            self.edge_to[w] = edge
            self._transfers[w] = transfers
            pq.insert(cost, w)

    def has_path_to(self, target: str) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return self.dist_to.get(target, math.inf) < math.inf

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Returns:
            (stations, edges) where stations starts with the source and ends with
            the target, and edges[i] connects stations[i] to stations[i + 1].
            Both lists are empty if the target is unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        edges: List[Edge] = []
        vertex = target
        while vertex != self.source:
            edge = self.edge_to[vertex]
            if edge is None:  # defensive; should not happen when reachable
                return [], []
            edges.append(edge)
            vertex = edge.source
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes on the best path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(1 for i in range(1, len(edges)) if edges[i - 1].line != edges[i].line)

    def get_distance(self, target: str) -> float:
        """Return the physical distance in meters of the best path to ``target``."""
        _, edges = self.path_with_edges(target)
        return sum(edge.distance for edge in edges)


def find_route(network: SubwayNetwork, start: str, end: str,
               config: Optional[PathfindingConfig] = None) -> Route:
    """Compute the route between two stations given by name.

    Args:
        network: the loaded subway network.
        start: official starting station name.
        end: official ending station name.
        config: query configuration (defaults to shortest distance).

    Returns:
        A ``Route`` with station names, segments, transfers, distance and time.

    Raises:
        KeyError: if a station name is unknown.
        PathNotFoundError: if no path satisfies the constraints.
    """
    config = config or PathfindingConfig()
    source_number = network.station_number(start)
    target_number = network.station_number(end)
    sp = ShortestPath(network.graph, source_number, config)
    if not sp.has_path_to(target_number):
        raise PathNotFoundError(
            f"no route found from '{start}' to '{end}' with the given constraints")

    numbers, edges = sp.path_with_edges(target_number)
    names = [network.station_name(number) for number in numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfer_count = sp.get_transfer_count(target_number)

    segments: List[RouteSegment] = []
    for index, edge in enumerate(edges):
        if index == 0 or edge.line != edges[index - 1].line:
            segments.append(RouteSegment(from_station=names[index], to_station=names[index + 1],
                                         distance_meters=0.0, line=edge.line))
        segment = segments[-1]
        segment.distance_meters += edge.distance
        segment.to_station = names[index + 1]

    transfers: List[Transfer] = []
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            transfers.append(Transfer(station_name=names[index],
                                      from_line=edges[index - 1].line,
                                      to_line=edges[index].line))

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return Route(
        station_sequence=names,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=calculate_estimated_time(total_distance, transfer_count),
        segments=segments,
        transfers=transfers,
        lines=lines,
    )
