"""
Path calculation for the subway network.

Implements a binary-heap based Dijkstra search over the state space
(station, line of the last edge). Tracking the line allows transfers to be
counted and penalised correctly at multi-line interchange stations.

Supported modes:
    shortest_distance: minimise total physical distance (meters).
    least_transfer:    minimise number of transfers, distance as tie-breaker.
    comprehensive:     distance plus a fixed penalty per transfer.
"""

import heapq
import itertools
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score penalty for each transfer in comprehensive mode (meters equivalent).
TRANSFER_PENALTY_METERS = 1000.0
# Cost of one transfer in least_transfer mode; large enough to dominate distance.
LEAST_TRANSFER_WEIGHT = 1e9
# Multiplier applied to distances of edges outside the preferred lines.
NON_PREFERRED_LINE_FACTOR = 1.5


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items with equal priority are returned in insertion order.
    """

    def __init__(self):
        self.heap = []
        self._counter = itertools.count()

    @property
    def size(self):
        """Number of items currently in the queue."""
        return len(self.heap)

    def is_empty(self):
        """Return True when the queue holds no items."""
        return not self.heap

    def insert(self, item, priority):
        """Insert an item with the given priority."""
        heapq.heappush(self.heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self.heap:
            raise IndexError("priority queue is empty")
        priority, _, item = heapq.heappop(self.heap)
        return priority, item


@dataclass
class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines favoured by the search (others are penalised).
    """

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)

    def validate(self):
        """Validate the configuration values.

        Raises:
            ValueError: If the mode is unknown or max_transfers is negative.
        """
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown path mode '{self.mode}'")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        if self.preferred_lines is None:
            self.preferred_lines = []


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Attributes:
        dist_to: station number -> physical distance (meters) of the best path.
        cost_to: station number -> optimisation cost of the best path.
    """

    def __init__(self, graph, source, config=None):
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()

        self.dist_to = {}
        self.cost_to = {}
        self._start = (source, None)
        self._state_cost = {}
        self._state_dist = {}
        self._state_transfers = {}
        self._state_parent = {}
        self._best_state = {}
        self._run()

    def _edge_cost(self, edge, is_transfer):
        """Compute the optimisation cost of traversing an edge."""
        distance = edge.weight
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            distance *= NON_PREFERRED_LINE_FACTOR

        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return distance + (LEAST_TRANSFER_WEIGHT if is_transfer else 0.0)
        if mode == MODE_COMPREHENSIVE:
            return distance + (TRANSFER_PENALTY_METERS if is_transfer else 0.0)
        return distance

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        self._state_cost[self._start] = 0.0
        self._state_dist[self._start] = 0.0
        self._state_transfers[self._start] = 0

        pq = MinPQ()
        pq.insert(self._start, 0.0)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost > self._state_cost[state]:
                continue  # stale queue entry
            node, line = state

            for edge in self.graph.neighbors(node):
                is_transfer = line is not None and edge.line != line
                transfers = self._state_transfers[state] + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                next_state = (edge.dest, edge.line)
                new_cost = cost + self._edge_cost(edge, is_transfer)
                if new_cost < self._state_cost.get(next_state, math.inf):
                    self._state_cost[next_state] = new_cost
                    self._state_dist[next_state] = self._state_dist[state] + edge.weight
                    self._state_transfers[next_state] = transfers
                    self._state_parent[next_state] = (state, edge)
                    pq.insert(next_state, new_cost)

        # Collapse the state space into per-station results.
        for state, state_cost in self._state_cost.items():
            node = state[0]
            if node not in self._best_state or state_cost < self.cost_to[node]:
                self.cost_to[node] = state_cost
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]

    def has_path(self, target):
        """Return True if ``target`` (station number) is reachable."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the station sequence and edge sequence from source to target.

        Args:
            target: Station number of the destination.

        Returns:
            tuple: ``(station_numbers, edges)`` where ``station_numbers`` starts
            with the source and ends with the target. Returns ``([], [])`` if the
            target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []

        edges = []
        current = state
        while current != self._start:
            parent, edge = self._state_parent[current]
            edges.append(edge)
            current = parent
        edges.reverse()
        nodes = [self.source] + [edge.dest for edge in edges]
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``."""
        state = self._best_state.get(target)
        if state is None:
            return 0
        return self._state_transfers.get(state, 0)


@dataclass
class Path:
    """A computed route, ready for reporting.

    Attributes:
        stations: Station names in travel order (start to end).
        station_numbers: Station numbers in travel order.
        edges: Edges traversed in order.
        total_distance: Total distance in meters.
        transfer_count: Number of line changes.
        involved_lines: Unique line names used, in order of first use.
        mode: Query mode used.
        transfers: Transfer details, each with station, from_line, to_line, all_lines.
        segments: Continuous single-line segments, each with line and stations.
    """

    stations: List[str]
    station_numbers: List[str]
    edges: List[Edge]
    total_distance: float
    transfer_count: int
    involved_lines: List[str]
    mode: str
    transfers: List[dict]
    segments: List[dict]


def find_path(graph, number_to_name, source, target, config=None):
    """Compute the best route between two station numbers.

    Args:
        graph: The ``Graph`` instance.
        number_to_name: Mapping from station number to official station name.
        source: Station number of the origin.
        target: Station number of the destination.
        config: Optional ``PathfindingConfig``.

    Returns:
        Path or None: The route, or None if no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    search = ShortestPath(graph, source, config)
    if not search.has_path(target):
        return None

    numbers, edges = search.path_with_edges(target)
    names = [number_to_name[number] for number in numbers]

    segments = []
    transfers = []
    if edges:
        seg_line = edges[0].line
        seg_stations = [names[0], names[1]]
        for index in range(1, len(edges)):
            edge = edges[index]
            if edge.line != seg_line:
                segments.append({"line": seg_line, "stations": seg_stations})
                station_name = names[index]
                transfers.append({
                    "station": station_name,
                    "from_line": seg_line,
                    "to_line": edge.line,
                    "all_lines": graph.lines_of(station_name),
                })
                seg_line = edge.line
                seg_stations = [station_name]
            seg_stations.append(names[index + 1])
        segments.append({"line": seg_line, "stations": seg_stations})

    involved = []
    for edge in edges:
        if edge.line not in involved:
            involved.append(edge.line)

    total_distance = sum(edge.weight for edge in edges)
    return Path(
        stations=names,
        station_numbers=numbers,
        edges=edges,
        total_distance=total_distance,
        transfer_count=len(transfers),
        involved_lines=involved,
        mode=config.mode,
        transfers=transfers,
        segments=segments,
    )
