"""Path finding: indexed min priority queue, Dijkstra shortest path and route assembly.

Dijkstra runs over "labelled states" (station, line-of-arrival) so that transfer
counts, maximum transfer limits and line preferences can be handled exactly.
The priority queue is a binary heap, giving O((V+E) log V) behaviour.
"""
from typing import Any, Dict, Hashable, List, Optional, Tuple

from fare_calculator import calculate_estimated_time
from models import Edge, Graph, LineSegment, Route, TransferPoint

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in meters-equivalent) per transfer, used by the comprehensive mode.
TRANSFER_PENALTY_M = 500.0
# Penalty (in meters-equivalent) per edge on a non-preferred line.
LINE_PREFERENCE_PENALTY_M = 300.0


class NoRouteError(Exception):
    """Raised when no route satisfies the query constraints."""


def normalize_line(name: Any) -> str:
    """Normalize a line name for comparison (ignores spaces and case)."""
    return "".join(str(name).split()).casefold()


class MinPQ:
    """Indexed binary min-heap priority queue.

    Keys are unique; ``decrease_key`` and ``put`` update priorities in O(log n).
    """

    def __init__(self, capacity: int = 0):
        self.capacity = capacity
        self._keys: List[Hashable] = []
        self._priorities: List[Any] = []
        self._positions: Dict[Hashable, int] = {}

    @property
    def size(self) -> int:
        """Number of keys currently in the queue."""
        return len(self._keys)

    def is_empty(self) -> bool:
        """Return True if the queue holds no keys."""
        return not self._keys

    def contains(self, key: Hashable) -> bool:
        """Return True if ``key`` is currently queued."""
        return key in self._positions

    def priority_of(self, key: Hashable) -> Any:
        """Return the priority of a queued key."""
        return self._priorities[self._positions[key]]

    def min_key(self) -> Hashable:
        """Return the key with the smallest priority without removing it."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        return self._keys[0]

    def insert(self, key: Hashable, priority: Any) -> None:
        """Insert a new key with the given priority."""
        if key in self._positions:
            raise ValueError(f"key {key!r} is already in the queue")
        self._keys.append(key)
        self._priorities.append(priority)
        pos = len(self._keys) - 1
        self._positions[key] = pos
        self._swim(pos)

    def decrease_key(self, key: Hashable, priority: Any) -> None:
        """Lower the priority of a queued key."""
        pos = self._positions[key]
        if priority > self._priorities[pos]:
            raise ValueError("new priority must not be greater than the current one")
        self._priorities[pos] = priority
        self._swim(pos)

    def put(self, key: Hashable, priority: Any) -> None:
        """Insert the key, or decrease its priority if it is already queued and the new one is lower."""
        if key in self._positions:
            if priority < self.priority_of(key):
                self.decrease_key(key, priority)
        else:
            self.insert(key, priority)

    def del_min(self) -> Hashable:
        """Remove and return the key with the smallest priority."""
        if not self._keys:
            raise IndexError("priority queue is empty")
        top = self._keys[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._priorities.pop()
        del self._positions[top]
        if self._keys:
            self._sink(0)
        return top

    # ----------------------------------------------------------- heap helpers
    def _less(self, i: int, j: int) -> bool:
        return self._priorities[i] < self._priorities[j]

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._priorities[i], self._priorities[j] = self._priorities[j], self._priorities[i]
        self._positions[self._keys[i]] = i
        self._positions[self._keys[j]] = j

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k: int) -> None:
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(k, child)
                k = child
            else:
                break


class PathfindingConfig:
    """Query configuration for path computation.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines that are preferred; travelling on other lines is penalised.
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE, max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None):
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])
        self.validate()

    def validate(self) -> None:
        """Raise ValueError if the configuration is inconsistent."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")


class ShortestPath:
    """Dijkstra shortest path from a source station over the subway graph.

    Attributes:
        dist_to: Real travelled distance (meters) to each reachable station number.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None):
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._transfers: Dict[int, int] = {}
        self._final_state: Dict[int, Tuple[int, Optional[str]]] = {}
        self._pred: Dict[Tuple[int, Optional[str]], Any] = {}
        self._preferred = {normalize_line(l) for l in self.config.preferred_lines}
        self._run()

    def _cost(self, dist: float, transfers: int, penalty: float) -> Any:
        """Priority used by the priority queue, depending on the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, dist + penalty)
        if mode == MODE_COMPREHENSIVE:
            return dist + penalty + TRANSFER_PENALTY_M * transfers
        return (dist + penalty, transfers)

    def _penalty(self, edge: Edge) -> float:
        """Line preference penalty for travelling along an edge."""
        if self._preferred and normalize_line(edge.line) not in self._preferred:
            return LINE_PREFERENCE_PENALTY_M
        return 0.0

    def _run(self) -> None:
        """Execute Dijkstra over (station, line) states."""
        start = (self.source, None)
        info: Dict[Tuple[int, Optional[str]], Tuple[float, int, float]] = {start: (0.0, 0, 0.0)}
        best: Dict[Tuple[int, Optional[str]], Any] = {start: self._cost(0.0, 0, 0.0)}
        self._pred[start] = None
        pq = MinPQ()
        pq.insert(start, best[start])
        max_tr = self.config.max_transfers

        while not pq.is_empty():
            state = pq.del_min()
            vertex, current_line = state
            dist, transfers, penalty = info[state]

            # The first time a station is settled is its optimal label.
            if vertex not in self.dist_to:
                self.dist_to[vertex] = dist
                self._transfers[vertex] = transfers
                self._final_state[vertex] = state

            for edge in self.graph.neighbors(vertex):
                new_tr = transfers + (1 if current_line is not None and edge.line != current_line else 0)
                if max_tr is not None and new_tr > max_tr:
                    continue
                new_dist = dist + edge.distance
                new_pen = penalty + self._penalty(edge)
                nstate = (edge.dest, edge.line)
                ncost = self._cost(new_dist, new_tr, new_pen)
                if nstate not in best or ncost < best[nstate]:
                    best[nstate] = ncost
                    info[nstate] = (new_dist, new_tr, new_pen)
                    self._pred[nstate] = (state, edge)
                    pq.put(nstate, ncost)

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the shortest path to ``target``.

        Returns empty lists if the target is unreachable under the constraints.
        """
        if target not in self._final_state:
            return [], []
        state = self._final_state[target]
        stations: List[int] = []
        edges: List[Edge] = []
        while True:
            stations.append(state[0])
            link = self._pred.get(state)
            if link is None:
                break
            prev_state, edge = link
            edges.append(edge)
            state = prev_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of line changes on the path to ``target`` (0 if unreachable)."""
        return self._transfers.get(target, 0)


def _build_segments(station_names: List[str], edges: List[Edge]) -> List[LineSegment]:
    """Group consecutive edges on the same line into segments."""
    segments: List[LineSegment] = []
    if not edges:
        return segments
    current_line = edges[0].line
    seg_stations = [station_names[0]]
    seg_distance = 0.0
    for i, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(LineSegment(current_line, seg_stations, seg_distance))
            current_line = edge.line
            seg_stations = [station_names[i]]
            seg_distance = 0.0
        seg_stations.append(station_names[i + 1])
        seg_distance += edge.distance
    segments.append(LineSegment(current_line, seg_stations, seg_distance))
    return segments


def _build_transfer_points(station_names: List[str], edges: List[Edge], graph: Graph) -> List[TransferPoint]:
    """Identify stations where the route changes line."""
    points: List[TransferPoint] = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            name = station_names[i]
            lines = graph.lines_of_station(name)
            for line in (edges[i - 1].line, edges[i].line):
                if line not in lines:
                    lines.append(line)
            points.append(TransferPoint(name, lines))
    return points


def find_route(network, start_name: str, end_name: str, config: Optional[PathfindingConfig] = None) -> Route:
    """Compute the best route between two stations of a ``SubwayNetwork``.

    Raises:
        NoRouteError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    source = network.get_number(start_name)
    target = network.get_number(end_name)
    sp = ShortestPath(network.graph, source, config)
    if target not in sp.dist_to:
        raise NoRouteError(
            f"no route found from '{start_name}' to '{end_name}' under the current constraints"
        )
    numbers, edges = sp.path_with_edges(target)
    names = [network.get_name(n) for n in numbers]
    total = float(sum(e.distance for e in edges))
    transfers = sp.get_transfer_count(target)
    segments = _build_segments(names, edges)
    lines_involved: List[str] = []
    for edge in edges:
        if edge.line not in lines_involved:
            lines_involved.append(edge.line)
    transfer_points = _build_transfer_points(names, edges, network.graph)
    minutes = calculate_estimated_time(total, transfers)
    return Route(
        station_sequence=names,
        total_distance_meters=total,
        transfer_count=transfers,
        estimated_time_minutes=minutes,
        lines_involved=lines_involved,
        transfer_points=transfer_points,
        segments=segments,
    )
