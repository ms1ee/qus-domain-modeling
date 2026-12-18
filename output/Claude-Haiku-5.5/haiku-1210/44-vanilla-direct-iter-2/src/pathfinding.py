"""Path calculation: priority queue, Dijkstra shortest path and route planning.

Dijkstra's algorithm is run over states of the form (station, line of the
last edge). This allows the number of line changes (transfers) to be
tracked exactly, which is required for the minimum-transfer and comprehensive
modes. Each state is settled at most once, and a binary heap is used as the
priority queue, giving O((V+E) log V) behaviour for the shortest-distance mode.
"""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field
from typing import List, Optional

from models import Edge, InvalidInputError, NoRouteError, StationNotFoundError

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) of one transfer in comprehensive mode:
# a transfer costs about 5 minutes, and 1 km costs about 1.5 minutes -> ~3.33 km.
TRANSFER_PENALTY_M = 3333.0

# Extra cost (meters) added for travelling on a non-preferred line when a
# line preference is configured.
PREFERENCE_PENALTY_M = 1000.0


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are preferred.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise InvalidInputError(f"unknown query mode '{mode}'")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise InvalidInputError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class MinPQ:
    """Min priority queue implemented on top of a binary heap (heapq).

    Items with equal keys are returned in insertion order.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, item):
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def del_min(self):
        """Remove and return (key, item) with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self):
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: station number -> actual travelled distance (meters) of the
            optimal path found to that station.
        transfers_to: station number -> number of transfers on that path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise StationNotFoundError(f"station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._state_key = {}
        self._state_eff = {}
        self._state_dist = {}
        self._state_tr = {}
        self._edge_to = {}
        self._best_state = {}
        self._run()

    def _cost_key(self, transfers, eff_dist):
        """Return the comparable cost of a state according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, eff_dist)
        if mode == MODE_COMPREHENSIVE:
            return (eff_dist + TRANSFER_PENALTY_M * transfers,)
        return (eff_dist,)

    def _run(self):
        start = (self.source, None)
        self._state_eff[start] = 0.0
        self._state_dist[start] = 0
        self._state_tr[start] = 0
        self._state_key[start] = self._cost_key(0, 0.0)

        pq = MinPQ()
        pq.insert(self._state_key[start], start)
        settled = set()
        max_tr = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            # Costs never decrease along a path, so the first settled state of a
            # station is its optimal state.
            if node not in self._best_state:
                self._best_state[node] = state

            eff = self._state_eff[state]
            dist = self._state_dist[state]
            tr = self._state_tr[state]

            for edge in self.graph.adj(node):
                nxt = edge.other(node)
                new_tr = tr + (1 if line is not None and edge.line != line else 0)
                if max_tr is not None and new_tr > max_tr:
                    continue
                penalty = PREFERENCE_PENALTY_M if preferred and edge.line not in preferred else 0.0
                new_eff = eff + edge.distance + penalty
                new_state = (nxt, edge.line)
                if new_state in settled:
                    continue
                new_key = self._cost_key(new_tr, new_eff)
                old_key = self._state_key.get(new_state)
                if old_key is None or new_key < old_key:
                    self._state_key[new_state] = new_key
                    self._state_eff[new_state] = new_eff
                    self._state_dist[new_state] = dist + edge.distance
                    self._state_tr[new_state] = new_tr
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_key, new_state)

        for node, state in self._best_state.items():
            self.dist_to[node] = self._state_dist[state]
            self.transfers_to[node] = self._state_tr[state]

    def has_path_to(self, target) -> bool:
        return target in self._best_state

    def path_with_edges(self, target):
        """Return (station numbers, edges) of the optimal path from source to target.

        Returns ([], []) if the target is unreachable under the query constraints.
        """
        if target == self.source:
            return [self.source], []
        state = self._best_state.get(target)
        if state is None:
            return [], []
        nodes = []
        edges = []
        while state in self._edge_to:
            prev, edge = self._edge_to[state]
            edges.append(edge)
            nodes.append(state[0])
            state = prev
        nodes.append(self.source)
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of line changes along the optimal path to target."""
        _, edges = self.path_with_edges(target)
        count = 0
        prev_line = None
        for edge in edges:
            if prev_line is not None and edge.line != prev_line:
                count += 1
            prev_line = edge.line
        return count


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations served by one line."""

    line: str
    start: str
    end: str
    stations: List[str] = field(default_factory=list)
    distance: float = 0


@dataclass
class TransferInfo:
    """A transfer event at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """Complete result of a path query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    station_names: List[str]
    edges: List[Edge]
    total_distance: float
    transfer_count: int
    transfers: List[TransferInfo]
    segments: List[RouteSegment]
    lines: List[str]


def _build_segments(names, edges):
    segments = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(
                RouteSegment(
                    line=edge.line,
                    start=names[i],
                    end=names[i + 1],
                    stations=[names[i], names[i + 1]],
                    distance=edge.distance,
                )
            )
        else:
            seg = segments[-1]
            seg.end = names[i + 1]
            seg.stations.append(names[i + 1])
            seg.distance += edge.distance
    return segments


def plan_route(network, start_name, end_name, config=None) -> RouteResult:
    """Plan a route between two stations given by (possibly non-standard) names.

    Args:
        network: a network.SubwayNetwork instance.
        start_name: starting station name entered by the user.
        end_name: ending station name entered by the user.
        config: PathfindingConfig (defaults to shortest-distance mode).

    Raises:
        StationNotFoundError: if a station name cannot be resolved.
        InvalidInputError: if start and end are the same station.
        NoRouteError: if no path satisfies the constraints.
    """
    config = config or PathfindingConfig()
    start = network.resolve_station(start_name)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_name}' does not exist, please check the station name"
        )
    end = network.resolve_station(end_name)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_name}' does not exist, please check the station name"
        )
    if start == end:
        raise InvalidInputError("Starting station cannot be the same as the ending station")

    source = network.get_number(start)
    target = network.get_number(end)
    sp = ShortestPath(network.graph, source, config)
    nodes, edges = sp.path_with_edges(target)
    if not edges:
        if config.max_transfers is not None:
            raise NoRouteError(
                f"No route from '{start}' to '{end}' within {config.max_transfers} transfer(s)"
            )
        raise NoRouteError(f"No route found from '{start}' to '{end}'")

    names = [network.get_name(n) for n in nodes]
    segments = _build_segments(names, edges)
    transfers = [
        TransferInfo(
            station=segments[i].start,
            from_line=segments[i - 1].line,
            to_line=segments[i].line,
        )
        for i in range(1, len(segments))
    ]
    lines = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        station_names=names,
        edges=edges,
        total_distance=sum(e.distance for e in edges),
        transfer_count=sp.get_transfer_count(target),
        transfers=transfers,
        segments=segments,
        lines=lines,
    )
