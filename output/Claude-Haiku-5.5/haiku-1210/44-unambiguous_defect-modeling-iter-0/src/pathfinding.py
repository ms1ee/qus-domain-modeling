"""Shortest-path computation over the subway network.

Dijkstra's algorithm is run over labelled states ``(station, arrival line)``
so that line changes (transfers) can be counted and constrained. Three query
modes are supported:

    shortest_distance : minimise total distance (plus preference penalties)
    least_transfer    : minimise number of transfers, then distance
    comprehensive     : minimise distance plus a penalty per transfer
"""

import itertools
import heapq
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)
DEFAULT_MODE = MODE_COMPREHENSIVE

# Distance-equivalent cost (meters) of one transfer, used in comprehensive mode.
TRANSFER_PENALTY_METERS = 1500.0
# Distance-equivalent cost (meters) of riding an edge not on a preferred line.
PREFERENCE_PENALTY_METERS = 800.0

State = Tuple[str, Optional[str]]


class PathfindingError(Exception):
    """Raised for invalid path-finding configuration or inputs."""


class PathNotFoundError(PathfindingError):
    """Raised when no route satisfies the requested constraints."""


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines to favour; edges on other lines are penalised.
    """

    def __init__(self, mode: str = DEFAULT_MODE, max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise PathfindingError(
                f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if (isinstance(max_transfers, bool) or not isinstance(max_transfers, int)
                    or max_transfers < 0):
                raise PathfindingError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary min-heap priority queue (heap-based, O(log n) insert/delete-min).

    Ties are broken by insertion order so that items themselves never need
    to be comparable.
    """

    def __init__(self) -> None:
        self._heap: List[tuple] = []
        self._counter = itertools.count()

    def insert(self, key, item) -> None:
        """Insert ``item`` with priority ``key``."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def is_empty(self) -> bool:
        return not self._heap

    def size(self) -> int:
        return len(self._heap)


class _Label:
    """Best known cost information for one search state."""

    __slots__ = ("key", "transfers", "distance", "penalty", "prev", "edge")

    def __init__(self, key, transfers: int, distance: float, penalty: float,
                 prev: Optional[State], edge: Optional[Edge]) -> None:
        self.key = key
        self.transfers = transfers
        self.distance = distance
        self.penalty = penalty
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra's shortest-path computation from a single source station.

    Attributes:
        dist_to: station number -> actual distance (meters) of the best path.
        transfers_to: station number -> number of transfers on the best path.
    """

    def __init__(self, graph: Graph, source: str,
                 config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_number(source):
            raise PathfindingError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[str, float] = {}
        self.transfers_to: Dict[str, int] = {}
        self._labels: Dict[State, _Label] = {}
        self._best_state: Dict[str, State] = {}
        self._run()

    # ------------------------------------------------------------------
    # Cost model
    # ------------------------------------------------------------------
    def _key(self, transfers: int, distance: float, penalty: float) -> tuple:
        """Return the lexicographic priority key for a label."""
        cost = distance + penalty
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (cost, transfers)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        return (cost + TRANSFER_PENALTY_METERS * transfers, transfers)

    def _penalty_for(self, edge: Edge) -> float:
        """Penalty for riding an edge that is not on a preferred line."""
        preferred = self.config.preferred_lines
        if preferred and edge.line not in preferred:
            return PREFERENCE_PENALTY_METERS
        return 0.0

    # ------------------------------------------------------------------
    # Dijkstra main loop
    # ------------------------------------------------------------------
    def _run(self) -> None:
        start_state: State = (self.source, None)
        start_label = _Label(self._key(0, 0.0, 0.0), 0, 0.0, 0.0, None, None)
        self._labels[start_state] = start_label

        pq = MinPQ()
        pq.insert(start_label.key, start_state)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            label = self._labels[state]
            node, arrival_line = state

            for edge in self.graph.get_edges(node):
                nxt = edge.other(node)
                is_transfer = arrival_line is not None and edge.line != arrival_line
                transfers = label.transfers + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state: State = (nxt, edge.line)
                if next_state in settled:
                    continue
                distance = label.distance + edge.weight
                penalty = label.penalty + self._penalty_for(edge)
                key = self._key(transfers, distance, penalty)
                old = self._labels.get(next_state)
                if old is None or key < old.key:
                    self._labels[next_state] = _Label(
                        key, transfers, distance, penalty, state, edge)
                    pq.insert(key, next_state)

        # Pick the best state for every reached station.
        for state, label in self._labels.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or label.key < self._labels[current].key:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            label = self._labels[state]
            self.dist_to[node] = label.distance
            self.transfers_to[node] = label.transfers

    # ------------------------------------------------------------------
    # Query API
    # ------------------------------------------------------------------
    def has_path_to(self, target: str) -> bool:
        """Return True when ``target`` is reachable under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target: str) -> Tuple[List[str], List[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Returns ``([], [])`` when the target is unreachable. For the source
        itself the station list contains only the source and the edge list
        is empty.
        """
        state = self._best_state.get(target)
        if state is None:
            return [], []
        stations: List[str] = []
        edges: List[Edge] = []
        current: Optional[State] = state
        while current is not None:
            label = self._labels[current]
            stations.append(current[0])
            if label.edge is not None:
                edges.append(label.edge)
            current = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes on the best path to ``target``.

        Returns 0 when the target is unreachable; check ``has_path_to`` first.
        """
        return self.transfers_to.get(target, 0)


# ----------------------------------------------------------------------
# Path result model used by reporting and the CLI
# ----------------------------------------------------------------------
@dataclass
class Segment:
    """A contiguous ride on a single line."""

    line: str
    start_station: str
    end_station: str
    station_count: int
    distance_m: float


@dataclass
class TransferPoint:
    """A place where the rider changes from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class PathResult:
    """Complete answer to a path query, expressed with station names."""

    mode: str
    start_station: str
    end_station: str
    station_names: List[str] = field(default_factory=list)
    edges: List[Edge] = field(default_factory=list)
    segments: List[Segment] = field(default_factory=list)
    transfers: List[TransferPoint] = field(default_factory=list)
    total_distance_m: float = 0.0
    transfer_count: int = 0
    lines: List[str] = field(default_factory=list)

    @property
    def total_distance_km(self) -> float:
        """Total distance converted from meters to kilometers."""
        return self.total_distance_m / 1000.0


def compute_path(graph: Graph, start_name: str, end_name: str,
                 config: Optional[PathfindingConfig] = None) -> PathResult:
    """Compute a path between two stations and describe it.

    Args:
        graph: The subway network.
        start_name: Starting station name.
        end_name: Ending station name.
        config: Query configuration (mode, transfer limit, preferences).

    Returns:
        A PathResult with station names, segments, transfers and totals.

    Raises:
        PathNotFoundError: if no route satisfies the constraints.
        PathfindingError: for invalid inputs.
    """
    config = config or PathfindingConfig()
    try:
        source = graph.number_of(start_name)
        target = graph.number_of(end_name)
    except KeyError as exc:
        raise PathfindingError(str(exc)) from exc

    sp = ShortestPath(graph, source, config)
    if not sp.has_path_to(target):
        limit = "unlimited" if config.max_transfers is None else config.max_transfers
        raise PathNotFoundError(
            f"No route found from '{start_name}' to '{end_name}' "
            f"(mode={config.mode}, max transfers={limit})")

    numbers, edges = sp.path_with_edges(target)
    names = [graph.name_of(number) for number in numbers]

    segments: List[Segment] = []
    transfers: List[TransferPoint] = []
    total = 0.0
    for index, edge in enumerate(edges):
        total += edge.weight
        if segments and segments[-1].line == edge.line:
            seg = segments[-1]
            seg.end_station = names[index + 1]
            seg.station_count += 1
            seg.distance_m += edge.weight
        else:
            if segments:
                transfers.append(TransferPoint(
                    station=names[index],
                    from_line=segments[-1].line,
                    to_line=edge.line))
            segments.append(Segment(
                line=edge.line,
                start_station=names[index],
                end_station=names[index + 1],
                station_count=2,
                distance_m=edge.weight))

    lines: List[str] = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)

    return PathResult(
        mode=config.mode,
        start_station=start_name,
        end_station=end_name,
        station_names=names,
        edges=edges,
        segments=segments,
        transfers=transfers,
        total_distance_m=total,
        transfer_count=len(transfers),
        lines=lines,
    )
