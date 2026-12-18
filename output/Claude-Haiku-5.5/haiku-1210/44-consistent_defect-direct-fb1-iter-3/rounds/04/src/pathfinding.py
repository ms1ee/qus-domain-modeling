"""Shortest path computation with Dijkstra's algorithm.

Search states are triples ``(station, arriving_line, transfers)``. Keeping the
arriving line in the state lets the search detect line changes (transfers)
exactly, and the transfer counter allows enforcing ``max_transfers``.

Supported modes:
    shortest_distance -- minimise the total distance in meters.
    least_transfer    -- minimise transfers first, then distance.
    comprehensive     -- minimise distance plus a transfer penalty expressed in
                         meters (about 5 minutes of travel time).
A soft penalty is added for edges that are not on the preferred lines; it only
influences route choice, the reported distance is always the real distance.
"""

import heapq
import itertools
from dataclasses import dataclass, field


MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)
DEFAULT_MODE = MODE_SHORTEST_DISTANCE

# Roughly 5 minutes of travel at 1.5 minutes per kilometer.
TRANSFER_PENALTY_METERS = 3333
# Penalty applied to each edge outside the preferred lines.
PREFERRED_LINE_PENALTY_METERS = 1000

INFINITY = float("inf")


class PathfindingError(ValueError):
    """Base error for path computation problems."""


class PathNotFoundError(PathfindingError):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode=DEFAULT_MODE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise PathfindingError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise PathfindingError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Min priority queue implemented on top of ``heapq``.

    Items with equal priority are returned in insertion order. Priorities may
    be any comparable values (numbers or tuples).
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, priority, item):
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def del_min(self):
        """Remove and return ``(priority, item)`` with the smallest priority."""
        if not self._heap:
            raise IndexError("del_min from an empty priority queue")
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def min_priority(self):
        """Return the smallest priority without removing the item."""
        if not self._heap:
            raise IndexError("min_priority of an empty priority queue")
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue contains no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class ShortestPath:
    """Single-source shortest paths using Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping from every station number in the graph to the real
            travelled distance (meters) of the selected route. Unreachable
            stations map to ``float('inf')``.
        source: Source station number.
        config: The ``PathfindingConfig`` in use.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise PathfindingError(f"Unknown source station number: {source!r}")
        self._graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to = {}
        self._start = (source, None, 0)
        self._cost = {}
        self._distance = {}
        self._transfers = {}
        self._penalty = {}
        self._edge_to = {}
        self._best_state = {}
        self._run()
        self._select_best_states()

    def _make_cost(self, distance, transfers, penalty):
        """Build the comparable cost of a partial path according to the mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_METERS * transfers + penalty,)
        return (distance + penalty,)

    def _run(self):
        """Run Dijkstra's algorithm over the state graph."""
        limit = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        start = self._start

        self._cost[start] = self._make_cost(0, 0, 0)
        self._distance[start] = 0
        self._transfers[start] = 0
        self._penalty[start] = 0

        pq = MinPQ()
        pq.insert(self._cost[start], start)

        while not pq.is_empty():
            cost, state = pq.del_min()
            if cost != self._cost[state]:
                continue  # stale queue entry (lazy deletion)

            station, line, _ = state
            base_distance = self._distance[state]
            transfers = self._transfers[state]
            penalty = self._penalty[state]

            for edge in self._graph.adjacent(station):
                new_transfers = transfers
                if line is not None and edge.line != line:
                    new_transfers += 1
                if limit is not None and new_transfers > limit:
                    continue

                new_distance = base_distance + edge.distance
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += PREFERRED_LINE_PENALTY_METERS

                new_cost = self._make_cost(new_distance, new_transfers, new_penalty)
                next_state = (edge.dest, edge.line, new_transfers if limit is not None else 0)
                old_cost = self._cost.get(next_state)
                if old_cost is None or new_cost < old_cost:
                    self._cost[next_state] = new_cost
                    self._distance[next_state] = new_distance
                    self._transfers[next_state] = new_transfers
                    self._penalty[next_state] = new_penalty
                    self._edge_to[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

    def _select_best_states(self):
        """Choose, for every station, the cheapest search state reaching it."""
        for state, cost in self._cost.items():
            station = state[0]
            if station == self.source:
                continue
            current = self._best_state.get(station)
            if current is None or cost < self._cost[current]:
                self._best_state[station] = state
        self._best_state[self.source] = self._start

        for station in self._graph.vertices():
            if station in self._best_state:
                self.dist_to[station] = self._distance[self._best_state[station]]
            else:
                self.dist_to[station] = INFINITY

    def has_path_to(self, target):
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the shortest path from the source to ``target``.

        The path is backtracked from the target and then reversed, so the
        result is ordered from the source to the target.

        Returns:
            tuple: ``(stations, edges)`` where ``stations`` lists station numbers
            from the source to ``target`` (inclusive) and ``edges`` lists the
            traversed edges in the same order. If the target is unreachable,
            both lists are empty.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = []
        edges = []
        while state != self._start:
            stations.append(state[0])
            previous, edge = self._edge_to[state]
            edges.append(edge)
            state = previous
        stations.append(self.source)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target):
        """Return the number of line transfers on the selected path to ``target``."""
        if target not in self._best_state:
            return 0
        return self._transfers[self._best_state[target]]


@dataclass
class RouteSegment:
    """A maximal run of consecutive edges travelled on the same line.

    Attributes:
        line: Line name.
        start: Station number where the segment starts.
        end: Station number where the segment ends.
        distance: Total distance of the segment in meters.
        stations: Station numbers along the segment in travel order.
    """

    line: str
    start: int
    end: int
    distance: int
    stations: list = field(default_factory=list)


@dataclass
class Route:
    """A complete route between two stations in travel order.

    Attributes:
        source: Starting station number.
        target: Ending station number.
        stations: Station numbers from start to end (inclusive).
        edges: Traversed edges from start to end.
        segments: Line segments in travel order.
        distance: Total distance in meters.
        transfer_count: Number of transfers.
    """

    source: int
    target: int
    stations: list
    edges: list
    segments: list
    distance: int
    transfer_count: int

    @property
    def lines(self):
        """Unique line names used by the route, in travel order."""
        seen = []
        for segment in self.segments:
            if segment.line not in seen:
                seen.append(segment.line)
        return seen

    @property
    def transfer_stations(self):
        """Station numbers where the route changes line, in travel order."""
        return [segment.end for segment in self.segments[:-1]]


def _build_segments(stations, edges):
    """Group consecutive edges with the same line into route segments."""
    segments = []
    for index, edge in enumerate(edges):
        start = stations[index]
        end = stations[index + 1]
        if segments and segments[-1].line == edge.line:
            current = segments[-1]
            current.end = end
            current.distance += edge.distance
            current.stations.append(end)
        else:
            segments.append(
                RouteSegment(
                    line=edge.line,
                    start=start,
                    end=end,
                    distance=edge.distance,
                    stations=[start, end],
                )
            )
    return segments


def find_route(graph, source, target, config=None):
    """Compute the best route between two stations.

    Args:
        graph: The subway ``Graph``.
        source: Starting station number.
        target: Ending station number.
        config: Optional ``PathfindingConfig``.

    Returns:
        Route: The route in travel order.

    Raises:
        PathNotFoundError: If no route satisfies the constraints.
        PathfindingError: For invalid station numbers or configuration.
    """
    shortest = ShortestPath(graph, source, config)
    if not shortest.has_path_to(target):
        raise PathNotFoundError("No route found between the given stations")

    stations, edges = shortest.path_with_edges(target)
    distance = sum(edge.distance for edge in edges)
    segments = _build_segments(stations, edges)
    return Route(
        source=source,
        target=target,
        stations=stations,
        edges=edges,
        segments=segments,
        distance=distance,
        transfer_count=shortest.get_transfer_count(target),
    )
