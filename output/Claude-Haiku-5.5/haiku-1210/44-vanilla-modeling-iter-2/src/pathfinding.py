"""Shortest-path computation (Dijkstra with a binary-heap priority queue) and route planning.

The search runs over states (station number, arriving line, transfers so far).
This makes transfer counting, the maximum transfer limit and line preference
exact, while keeping the Dijkstra invariant that costs never decrease along a path.
"""

import heapq
import itertools
from collections import namedtuple

from fare_calculator import (FareCalculationError, Sum_money,
                             calculate_estimated_time)

DEFAULT_MAX_TRANSFERS = 10

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite score: each transfer is equivalent to 1.5 km of travel.
TRANSFER_PENALTY_METERS = 1500.0
# Soft penalty applied to edges outside the preferred lines.
PREFERENCE_PENALTY_METERS = 2000.0


class NoRouteError(Exception):
    """Raised when no route exists under the given constraints."""


class PathCalculationError(Exception):
    """Raised when the path computation fails unexpectedly."""


class MinPQ:
    """Min priority queue implemented on a binary heap (heapq).

    Items are stored as (key, sequence, value) so that values are never compared.
    Insertion and removal cost O(log n).
    """

    def __init__(self):
        self.heap = []
        self._counter = itertools.count()

    @property
    def size(self):
        """Number of items in the queue."""
        return len(self.heap)

    def is_empty(self):
        """Return True if the queue has no items."""
        return not self.heap

    def insert(self, key, value):
        """Insert a value with a priority key."""
        heapq.heappush(self.heap, (key, next(self._counter), value))

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self.heap:
            raise IndexError("Priority queue is empty")
        return self.heap[0][0]

    def del_min(self):
        """Remove and return (key, value) with the smallest key."""
        if not self.heap:
            raise IndexError("Priority queue is empty")
        key, _, value = heapq.heappop(self.heap)
        return key, value


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of shortest_distance, least_transfer, comprehensive.
        max_transfers: Maximum number of transfers allowed.
        preferred_lines: Lines preferred by the passenger (list of names).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=DEFAULT_MAX_TRANSFERS,
                 preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
            raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines) if preferred_lines else []


# Label stored for each search state.
_Label = namedtuple("_Label", "cost distance transfers penalty prev edge")


class ShortestPath:
    """Dijkstra's algorithm over the subway graph.

    Attributes:
        algorithm: Name of the algorithm used.
        source: Source station number.
        dist_to: dict station number -> travelled distance (meters) of the best path.
        transfers_to: dict station number -> transfers of the best path.
    """

    algorithm = "Dijkstra"

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise ValueError(f"Source node '{source}' is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._labels = {}
        self._final = {}
        self._run()

    def _cost(self, distance, transfers, penalty):
        """Composite cost key for the configured mode (tuples compare lexicographically)."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + penalty + TRANSFER_PENALTY_METERS * transfers, distance)
        return (distance + penalty, transfers)

    def _run(self):
        """Execute Dijkstra's algorithm over (node, line, transfers) states."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_state = (self.source, None, 0)
        start_cost = self._cost(0.0, 0, 0.0)
        self._labels[start_state] = _Label(start_cost, 0.0, 0, 0.0, None, None)

        pq = MinPQ()
        pq.insert(start_cost, start_state)
        settled = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line, transfers = state
            label = self._labels[state]

            # The first settled state of a node is its best state.
            if node not in self._final:
                self._final[node] = state
                self.dist_to[node] = label.distance
                self.transfers_to[node] = label.transfers

            for edge in self.graph.adjacent(node):
                step_transfer = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + step_transfer
                if new_transfers > max_transfers:
                    continue
                new_state = (edge.dest, edge.line, new_transfers)
                if new_state in settled:
                    continue

                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_METERS
                new_distance = label.distance + edge.weight
                cost = self._cost(new_distance, new_transfers, penalty)

                old = self._labels.get(new_state)
                if old is None or cost < old.cost:
                    self._labels[new_state] = _Label(cost, new_distance, new_transfers,
                                                     penalty, state, edge)
                    pq.insert(cost, new_state)

    def has_path_to(self, target):
        """Return True if the target station is reachable under the constraints."""
        return target in self._final

    def path_with_edges(self, target):
        """Return the station sequence and the edges of the best path to target.

        Returns:
            (list[station number], list[Edge]). Both are empty if unreachable.
        """
        if not self.has_path_to(target):
            return [], []
        nodes = []
        edges = []
        state = self._final[target]
        while True:
            label = self._labels[state]
            nodes.append(state[0])
            if label.prev is None:
                break
            edges.append(label.edge)
            state = label.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the best path to target (0 if unreachable)."""
        return self.transfers_to.get(target, 0)


class Transfer:
    """A transfer at a station from one line to another."""

    def __init__(self, station_name, from_line, to_line):
        self.station_name = station_name
        self.from_line = from_line
        self.to_line = to_line

    def __repr__(self):
        return f"Transfer({self.station_name!r}, {self.from_line!r} -> {self.to_line!r})"


class Route:
    """A complete planned journey.

    Attributes:
        start, end: Canonical station names.
        config: PathfindingConfig used for the query.
        station_names: Ordered station names from start to end.
        edges: Ordered Edge objects travelled.
        total_distance: Total distance in meters.
        transfers: List of Transfer objects.
        lines: Ordered unique line names involved.
        fare: Fare in yuan.
        estimated_time: Estimated minutes.
    """

    def __init__(self, start, end, config, station_names, edges, total_distance,
                 transfers, lines, fare, estimated_time):
        self.start = start
        self.end = end
        self.config = config
        self.station_names = station_names
        self.edges = edges
        self.total_distance = total_distance
        self.transfers = transfers
        self.lines = lines
        self.fare = fare
        self.estimated_time = estimated_time

    @property
    def transfer_count(self):
        """Number of transfers on the route."""
        return len(self.transfers)


class RoutePlanner:
    """Plans routes between stations of a SubwayNetwork and computes fare and time."""

    def __init__(self, network):
        self.network = network

    def plan(self, start_name, end_name, config=None):
        """Compute the route between two stations.

        Raises:
            ValueError: For unknown stations or identical endpoints.
            NoRouteError: If no route satisfies the constraints.
            PathCalculationError: If the path search fails unexpectedly.
            FareCalculationError: If the fare cannot be computed.
        """
        config = config or PathfindingConfig()
        start = self.network.resolve_station_name(start_name)
        end = self.network.resolve_station_name(end_name)
        if start is None:
            raise ValueError(f"Starting station '{start_name}' does not exist, "
                             "please check the station name")
        if end is None:
            raise ValueError(f"Ending station '{end_name}' does not exist, "
                             "please check the station name")
        if start == end:
            raise ValueError("Starting station cannot be the same as the ending station")

        source = self.network.station_number(start)
        target = self.network.station_number(end)
        try:
            search = ShortestPath(self.network.graph, source, config)
            if not search.has_path_to(target):
                raise NoRouteError(f"No route found from '{start}' to '{end}' "
                                   f"within {config.max_transfers} transfer(s)")
            node_numbers, edges = search.path_with_edges(target)
        except NoRouteError:
            raise
        except Exception as exc:
            raise PathCalculationError(f"Path calculation failed: {exc}") from exc

        names = [self.network.station_name(number) for number in node_numbers]

        transfers = []
        for index in range(1, len(edges)):
            if edges[index - 1].line != edges[index].line:
                transfers.append(Transfer(names[index], edges[index - 1].line,
                                          edges[index].line))

        lines = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        total_distance = float(sum(edge.distance for edge in edges))
        try:
            fare = Sum_money(total_distance)
        except ValueError as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc
        estimated = calculate_estimated_time(total_distance, len(transfers))

        return Route(start, end, config, names, edges, total_distance,
                     transfers, lines, fare, estimated)
