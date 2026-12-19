"""Path calculation: Dijkstra's shortest path with a binary-heap priority queue.

The search runs over states ``(station_number, line_of_last_edge)`` so that line
changes (transfers) can be counted and constrained. Costs are tuples compared
lexicographically, which makes the three query modes share one implementation:

- shortest_distance: minimise (distance, transfers, off_preference)
- least_transfer:    minimise (transfers, distance, off_preference)
- comprehensive:     minimise a weighted score combining distance, transfers and
                     line preference

Note: when ``max_transfers`` is set, only the minimum-cost label per state is kept;
this is a standard heuristic and may, in rare cases, miss a route that satisfies the
limit only with a higher-cost label.
"""
import heapq
import itertools

from fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time

MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalties used by the comprehensive mode and line preference handling (meters-equivalent).
TRANSFER_PENALTY_M = 1000
PREFERENCE_PENALTY_M = 300


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query."""


class MinPQ:
    """Min priority queue implemented on top of a binary heap (heapq).

    Items are (key, value) pairs. A monotonically increasing sequence number breaks
    ties so that values never need to be comparable.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()

    def insert(self, key, value):
        """Insert a value with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), value))

    def delete_min(self):
        """Remove and return ``(key, value)`` with the smallest key."""
        key, _, value = heapq.heappop(self._heap)
        return key, value

    def min_key(self):
        """Return the smallest key without removing it."""
        return self._heap[0][0]

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self):
        return len(self._heap)


class PathfindingConfig:
    """Query configuration.

    Attributes:
        mode: One of MODES.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(self, mode="shortest_distance", max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {MODES}")
        if max_transfers is not None and (not isinstance(max_transfers, int) or max_transfers < 0):
            raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _Label:
    """Best known information for one search state."""

    __slots__ = ("cost", "distance", "transfers", "prev", "edge")

    def __init__(self, cost, distance, transfers, prev, edge):
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based route search from a single source station.

    Attributes:
        source: Source station number.
        dist_to: dict mapping reachable station number to total distance (meters)
            of the best route found for that station.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number {source}")
        self._graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._labels = {}
        self._best = {}
        self._run()

    def _edge_cost(self, distance, transfer, off_preference):
        """Return the cost increment tuple for traversing one edge."""
        mode = self.config.mode
        if mode == "shortest_distance":
            return (distance, transfer, off_preference)
        if mode == "least_transfer":
            return (transfer, distance, off_preference)
        score = distance + TRANSFER_PENALTY_M * transfer + PREFERENCE_PENALTY_M * off_preference
        return (score, 0, 0)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start_state = (self.source, None)
        zero = (0, 0, 0)
        self._labels[start_state] = _Label(zero, 0, 0, None, None)

        pq = MinPQ()
        pq.insert(zero, start_state)
        settled = set()

        while not pq.is_empty():
            cost, state = pq.delete_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state
            label = self._labels[state]

            for edge in self._graph.adjacent(node):
                nxt = edge.other(node)
                transfer = 1 if (line is not None and edge.line != line) else 0
                transfers = label.transfers + transfer
                if max_transfers is not None and transfers > max_transfers:
                    continue
                off_preference = 1 if (preferred and edge.line not in preferred) else 0
                increment = self._edge_cost(edge.weight, transfer, off_preference)
                new_cost = tuple(a + b for a, b in zip(label.cost, increment))

                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue
                old = self._labels.get(next_state)
                if old is not None and not new_cost < old.cost:
                    continue
                self._labels[next_state] = _Label(
                    new_cost, label.distance + edge.weight, transfers, state, edge)
                pq.insert(new_cost, next_state)

        # Select the best state for each station.
        for state, label in self._labels.items():
            node = state[0]
            best = self._best.get(node)
            if best is None or label.cost < self._labels[best].cost:
                self._best[node] = state
        for node, state in self._best.items():
            self.dist_to[node] = self._labels[state].distance

    def has_path(self, target):
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def _state_for(self, target):
        if target not in self._best:
            raise PathNotFoundError(f"No path to station number {target}")
        return self._best[target]

    def path_with_edges(self, target):
        """Return ``(station_numbers, edges)`` of the best path to ``target``.

        ``station_numbers`` starts with the source and ends with the target;
        ``edges`` has one entry fewer than ``station_numbers``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        state = self._state_for(target)
        nodes = []
        edges = []
        current = state
        while current is not None:
            label = self._labels[current]
            nodes.append(current[0])
            if label.edge is not None:
                edges.append(label.edge)
            current = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of line changes on the best path to ``target``."""
        return self._labels[self._state_for(target)].transfers


def build_segments(names, edges):
    """Group consecutive edges sharing a line into segments.

    Returns:
        list[dict]: Each dict has keys ``line`` and ``stations`` (list of names).
    """
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    current = [names[0], names[1]]
    for index in range(1, len(edges)):
        edge = edges[index]
        if edge.line == current_line:
            current.append(names[index + 1])
        else:
            segments.append({"line": current_line, "stations": current})
            current_line = edge.line
            current = [names[index], names[index + 1]]
    segments.append({"line": current_line, "stations": current})
    return segments


class RouteResult:
    """Outcome of a route query, consumed by the visualizer and CLI."""

    def __init__(self, start, end, config, station_names, edges, distance_m,
                 fare, transfer_count, estimated_time, transfers):
        self.start = start
        self.end = end
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.preferred_lines = list(config.preferred_lines)
        self.config = config
        self.station_names = list(station_names)
        self.edges = list(edges)
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time = estimated_time
        self.transfers = list(transfers)

    @property
    def lines(self):
        """Ordered unique list of line names used by the route."""
        ordered = []
        for edge in self.edges:
            if edge.line not in ordered:
                ordered.append(edge.line)
        return ordered

    @property
    def segments(self):
        """Line segments of the route (see build_segments)."""
        return build_segments(self.station_names, self.edges)


def _transfer_details(names, edges):
    """Return transfer station descriptions for the route."""
    details = []
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            details.append({
                "station": names[index],
                "from_line": edges[index - 1].line,
                "to_line": edges[index].line,
            })
    return details


def plan_route(network, start_name, end_name, config=None):
    """Compute the optimal route, fare and summary between two stations.

    Args:
        network: SubwayNetwork instance.
        start_name: Starting station name (standardized internally).
        end_name: Ending station name (standardized internally).
        config: PathfindingConfig or None for defaults.

    Returns:
        RouteResult

    Raises:
        StationNotFoundError: If a station does not exist.
        PathNotFoundError: If no route satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    config = config or PathfindingConfig()
    start_std, start_num = network.resolve_station(start_name)
    end_std, end_num = network.resolve_station(end_name)

    search = ShortestPath(network.graph, start_num, config)
    if not search.has_path(end_num):
        raise PathNotFoundError(f"no route between '{start_std}' and '{end_std}'"
                                f" under the given constraints")

    numbers, edges = search.path_with_edges(end_num)
    names = [network.station_name(n) for n in numbers]
    distance = sum(edge.weight for edge in edges)
    transfer_count = search.get_transfer_count(end_num)
    transfers = _transfer_details(names, edges)

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(str(exc)) from exc

    return RouteResult(start_std, end_std, config, names, edges, distance,
                       fare, transfer_count, estimated, transfers)
