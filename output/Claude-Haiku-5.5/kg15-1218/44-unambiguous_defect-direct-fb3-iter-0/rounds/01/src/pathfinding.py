"""Shortest path computation for the subway network.

The search is Dijkstra's algorithm running over labelled states
``(station, arriving_line, transfers_so_far)``. Tracking the arriving line lets
the algorithm count line changes (transfers) exactly and makes the
"minimum transfer", "maximum transfer limit" and "line preference" options
expressible in the same framework. A binary heap (``MinPQ``) provides the
priority queue, giving O((V+E) log V) behaviour.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per transfer, expressed in meters-equivalent.
# In least_transfer mode it dominates any realistic distance so that the
# number of transfers is minimised first and distance is the tie-breaker.
TRANSFER_COST_LEAST_TRANSFER = 10 ** 9
# In comprehensive mode a transfer is worth roughly 800 m of riding.
TRANSFER_COST_COMPREHENSIVE = 800.0
# Penalty in meters-equivalent for riding a non-preferred line.
LINE_PREFERENCE_PENALTY = 500.0
# Transfer ceiling used when no explicit maximum is configured.
DEFAULT_TRANSFER_CAP = 10


class PathNotFoundError(Exception):
    """Raised when no route satisfies the requested constraints."""


class MinPQ:
    """Binary min-heap priority queue keyed by a numeric priority.

    Implements insert, delete-min and min-priority operations in O(log n).
    """

    def __init__(self) -> None:
        self._priorities: List[float] = []
        self._items: list = []

    def __len__(self) -> int:
        return len(self._items)

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._items

    def insert(self, item, priority: float) -> None:
        """Insert ``item`` with the given priority."""
        self._priorities.append(priority)
        self._items.append(item)
        self._swim(len(self._items) - 1)

    def min_priority(self) -> float:
        """Return the smallest priority without removing it."""
        if not self._items:
            raise IndexError("priority queue is empty")
        return self._priorities[0]

    def del_min(self):
        """Remove and return the item with the smallest priority."""
        if not self._items:
            raise IndexError("priority queue is empty")
        top = self._items[0]
        last = len(self._items) - 1
        self._swap(0, last)
        self._priorities.pop()
        self._items.pop()
        if self._items:
            self._sink(0)
        return top

    def _swap(self, i: int, j: int) -> None:
        self._priorities[i], self._priorities[j] = self._priorities[j], self._priorities[i]
        self._items[i], self._items[j] = self._items[j], self._items[i]

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._priorities[k] >= self._priorities[parent]:
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k: int) -> None:
        n = len(self._items)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._priorities[child + 1] < self._priorities[child]:
                child += 1
            if self._priorities[k] <= self._priorities[child]:
                break
            self._swap(k, child)
            k = child


@dataclass
class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger; riding other lines
            is penalised. An empty list means no preference.
    """

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in MODES:
            raise ValueError(f"Unknown mode '{self.mode}', expected one of {', '.join(MODES)}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        if self.preferred_lines is None:
            self.preferred_lines = []


@dataclass
class _Label:
    """Best known label of a search state."""

    cost: float
    distance: int
    transfers: int
    prev: Optional[tuple]
    edge: Optional[Edge]


State = Tuple[int, Optional[str], int]


class ShortestPath:
    """Dijkstra-based shortest path computation from a source station.

    Attributes:
        dist_to: Mapping from station number to the real travelled distance
            (meters) of the best path found to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.dist_to: Dict[int, int] = {}
        self._labels: Dict[State, _Label] = {}
        self._best: Dict[int, State] = {}
        self._run()

    # ----- cost model --------------------------------------------------------
    def _transfer_cost(self) -> float:
        if self.config.mode == MODE_LEAST_TRANSFER:
            return float(TRANSFER_COST_LEAST_TRANSFER)
        if self.config.mode == MODE_COMPREHENSIVE:
            return TRANSFER_COST_COMPREHENSIVE
        return 0.0

    def _preference_penalty(self, edge: Edge) -> float:
        prefs = self.config.preferred_lines
        if prefs and edge.line not in prefs:
            return LINE_PREFERENCE_PENALTY
        return 0.0

    @staticmethod
    def _rank(label: _Label) -> tuple:
        return (label.cost, label.transfers, label.distance)

    # ----- Dijkstra ----------------------------------------------------------
    def _run(self) -> None:
        """Run Dijkstra's algorithm over the labelled state space."""
        max_transfers = self.config.max_transfers
        cap = max_transfers if max_transfers is not None else DEFAULT_TRANSFER_CAP
        transfer_cost = self._transfer_cost()

        start: State = (self.source, None, 0)
        self._labels[start] = _Label(0.0, 0, 0, None, None)
        pq = MinPQ()
        pq.insert(start, 0.0)
        settled = set()

        while not pq.is_empty():
            state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line, _ = state
            label = self._labels[state]

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                if nxt == node:
                    continue
                # Changing lines at this station counts as one transfer.
                switch = 1 if (line is not None and line != edge.line) else 0
                transfers = label.transfers + switch
                if transfers > cap:
                    continue
                cost = (
                    label.cost
                    + edge.weight
                    + self._preference_penalty(edge)
                    + switch * transfer_cost
                )
                next_state: State = (nxt, edge.line, transfers)
                if next_state in settled:
                    continue
                old = self._labels.get(next_state)
                if old is None or cost < old.cost:
                    self._labels[next_state] = _Label(
                        cost,
                        label.distance + edge.distance,
                        transfers,
                        state,
                        edge,
                    )
                    pq.insert(next_state, cost)

        # Select the best state for every reachable station.
        for state, label in self._labels.items():
            node = state[0]
            current = self._best.get(node)
            if current is None or self._rank(label) < self._rank(self._labels[current]):
                self._best[node] = state
        for node, state in self._best.items():
            self.dist_to[node] = self._labels[state].distance

    # ----- queries -----------------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configured limits."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Backtrack the best path to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list of
            station numbers from source to target and ``edges`` the traversed
            edges (``len(edges) == len(stations) - 1``). Both are empty if the
            target is unreachable.
        """
        if target not in self._best:
            return [], []
        stations: List[int] = []
        edges: List[Edge] = []
        state: Optional[State] = self._best[target]
        while state is not None:
            label = self._labels[state]
            stations.append(state[0])
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line transfers on the best path to ``target``.

        Returns 0 if the target is unreachable.
        """
        if target not in self._best:
            return 0
        return self._labels[self._best[target]].transfers


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    stations: List[str]
    segments: List[dict]
    transfers: List[dict]
    lines: List[str]
    distance_m: int
    transfer_count: int
    fare: int
    estimated_time_min: float
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)


def _transfer_details(names: List[str], edges: List[Edge]) -> List[dict]:
    """Identify transfer stations along a path."""
    details = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            details.append(
                {
                    "station": names[i],
                    "from_line": edges[i - 1].line,
                    "to_line": edges[i].line,
                }
            )
    return details


def _build_segments(names: List[str], edges: List[Edge]) -> List[dict]:
    """Group consecutive edges on the same line into segments."""
    segments: List[dict] = []
    seg_start = 0
    for i in range(len(edges)):
        is_last = i == len(edges) - 1
        if is_last or edges[i + 1].line != edges[i].line:
            segments.append(
                {
                    "line": edges[i].line,
                    "from": names[seg_start],
                    "to": names[i + 1],
                    "stations": names[seg_start : i + 2],
                    "distance_m": sum(e.distance for e in edges[seg_start : i + 1]),
                }
            )
            seg_start = i + 1
    return segments


def find_route(network, start_name: str, end_name: str, config: Optional[PathfindingConfig] = None) -> RouteResult:
    """Compute the route between two stations and assemble a full result.

    Args:
        network: A ``network.SubwayNetwork`` instance.
        start_name: Starting station name (standardised automatically).
        end_name: Ending station name (standardised automatically).
        config: Query configuration; defaults to shortest-distance mode.

    Returns:
        A ``RouteResult`` with station sequence, segments, transfers, distance,
        fare and estimated time.

    Raises:
        ValueError: For unknown stations, identical endpoints or invalid config.
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config or PathfindingConfig()
    config.validate()

    start = network.standardize_name(start_name)
    if start is None:
        raise ValueError(f"Starting station '{start_name}' does not exist, please check the station name")
    end = network.standardize_name(end_name)
    if end is None:
        raise ValueError(f"Ending station '{end_name}' does not exist, please check the station name")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = network.get_station_number(start)
    target = network.get_station_number(end)
    sp = ShortestPath(network.graph, source, config)
    if not sp.has_path_to(target):
        raise PathNotFoundError(
            f"No route found from '{start}' to '{end}' under the current settings"
        )

    nodes, edges = sp.path_with_edges(target)
    names = [network.get_station_name(n) for n in nodes]
    transfers = _transfer_details(names, edges)
    segments = _build_segments(names, edges)

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    distance = sum(edge.distance for edge in edges)
    transfer_count = len(transfers)
    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        stations=names,
        segments=segments,
        transfers=transfers,
        lines=lines,
        distance_m=distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time_min=estimated_time,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
    )
