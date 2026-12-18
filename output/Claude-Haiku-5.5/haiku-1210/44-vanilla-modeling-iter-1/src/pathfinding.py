"""Path calculation: priority queue, Dijkstra shortest path and route search.

Supported query modes:
    shortest_distance  minimise total distance (meters)
    least_transfer     minimise the number of line transfers
    comprehensive      minimise the composite estimated travel time

Line preference acts as a tie-breaker: among otherwise equal routes, the one
using more edges on preferred lines is chosen. The maximum transfer limit
prunes any route that would require more transfers than allowed.
"""

from fare_calculator import calculate_estimated_time
from models import Path, TransferStation

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Binary min-heap priority queue.

    Items are (key, value) pairs ordered by key. Operations run in O(log n),
    which gives Dijkstra's algorithm its O((V+E) log V) bound.
    """

    def __init__(self):
        self._keys = []
        self._values = []

    @property
    def heap_type(self) -> str:
        return "binary min-heap"

    def size(self) -> int:
        return len(self._keys)

    def is_empty(self) -> bool:
        return not self._keys

    def min_key(self):
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        return self._keys[0]

    def min_value(self):
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        return self._values[0]

    def insert(self, key, value) -> None:
        self._keys.append(key)
        self._values.append(value)
        self._swim(len(self._keys) - 1)

    def del_min(self):
        """Remove and return the (key, value) pair with the smallest key."""
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        top = (self._keys[0], self._values[0])
        last_key = self._keys.pop()
        last_value = self._values.pop()
        if self._keys:
            self._keys[0] = last_key
            self._values[0] = last_value
            self._sink(0)
        return top

    def _swap(self, i, j) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._values[i], self._values[j] = self._values[j], self._values[i]

    def _swim(self, k) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._keys[k] < self._keys[parent]:
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sink(self, k) -> None:
        n = len(self._keys)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._keys[child + 1] < self._keys[child]:
                child += 1
            if self._keys[child] < self._keys[k]:
                self._swap(k, child)
                k = child
            else:
                break


class PathfindingConfig:
    """Options controlling a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Line names preferred as tie-breakers.
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        if preferred_lines is None:
            preferred_lines = []
        elif isinstance(preferred_lines, str):
            preferred_lines = [preferred_lines]
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)


class ShortestPath:
    """Dijkstra's algorithm over the subway graph.

    The search state is ``(station, line_taken_to_arrive)`` so that transfer
    counts are exact. ``dist_to`` reports, for each reachable station, the
    total distance of its best route according to the active mode.

    Args:
        graph: The ``Graph`` to search.
        source: Source station number.
        config: Optional ``PathfindingConfig`` (defaults to shortest distance).
    """

    ALGORITHM_NAME = "Dijkstra"

    def __init__(self, graph, source, config=None):
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not part of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.algorithm_name = self.ALGORITHM_NAME
        self.mode = self.config.mode
        self.dist_to = {}
        self._labels = {}       # state -> (cost, distance, transfers, nonpreferred)
        self._prev = {}         # state -> (previous_state, edge)
        self._best_state = {}   # station -> finalized state
        self._run()

    def _cost(self, distance, transfers, nonpreferred):
        """Build the lexicographic cost tuple for the active mode."""
        if self.mode == MODE_LEAST_TRANSFER:
            return (transfers, nonpreferred, distance)
        if self.mode == MODE_COMPREHENSIVE:
            return (calculate_estimated_time(distance, transfers), nonpreferred, distance)
        return (distance, nonpreferred, transfers)

    def _run(self) -> None:
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_state = (self.source, None)
        start_cost = self._cost(0.0, 0, 0)
        self._labels[start_state] = (start_cost, 0.0, 0, 0)

        queue = MinPQ()
        queue.insert(start_cost, start_state)
        finalized = set()

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in finalized:
                continue
            finalized.add(state)

            vertex, line_in = state
            _, distance, transfers, nonpreferred = self._labels[state]
            if vertex not in self._best_state:
                self._best_state[vertex] = state
                self.dist_to[vertex] = distance

            for edge in self.graph.adjacent(vertex):
                neighbour = edge.other_end(vertex)
                next_state = (neighbour, edge.line)
                if next_state in finalized:
                    continue
                switched = line_in is not None and edge.line != line_in
                new_transfers = transfers + (1 if switched else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_distance = distance + edge.distance
                new_nonpreferred = nonpreferred + (1 if preferred and edge.line not in preferred else 0)
                new_cost = self._cost(new_distance, new_transfers, new_nonpreferred)
                old = self._labels.get(next_state)
                if old is None or new_cost < old[0]:
                    self._labels[next_state] = (new_cost, new_distance, new_transfers, new_nonpreferred)
                    self._prev[next_state] = (state, edge)
                    queue.insert(new_cost, next_state)

    def has_path_to(self, target) -> bool:
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Reconstruct the route to ``target``.

        Returns:
            A tuple ``(station_numbers, edges)`` where ``station_numbers``
            starts with the source and ends with ``target``, and ``edges``
            holds the traversed edges in order. Returns ``([], [])`` if the
            target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        nodes = [target]
        edges = []
        while state in self._prev:
            previous_state, edge = self._prev[state]
            edges.append(edge)
            nodes.append(previous_state[0])
            state = previous_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target) -> int:
        """Return the number of line transfers on the route to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._best_state:
            raise ValueError(f"Station {target} is unreachable from the source")
        return self._labels[self._best_state[target]][2]


def find_route(network, start_name, end_name, config=None) -> Path:
    """Compute the route between two official station names.

    Args:
        network: The ``SubwayNetwork`` to query.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: Optional ``PathfindingConfig``.

    Returns:
        A ``Path`` describing stations, edges, distance, transfers and time.

    Raises:
        ValueError: If start and end are identical or unknown.
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")
    if not network.has_station(start_name) or not network.has_station(end_name):
        raise ValueError("Start or end station is not part of the network")

    source = network.number_of(start_name)
    target = network.number_of(end_name)
    search = ShortestPath(network.graph, source, config)
    if not search.has_path_to(target):
        raise PathNotFoundError(
            f"No route found between '{start_name}' and '{end_name}' with the given constraints"
        )

    numbers, edges = search.path_with_edges(target)
    names = [network.name_of(number) for number in numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    lines_used = []
    for edge in edges:
        if edge.line not in lines_used:
            lines_used.append(edge.line)

    transfer_stations = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        next_line = edges[index].line
        if previous_line != next_line:
            station_name = names[index]
            interchange = network.get_station_lines(station_name)
            for line in (previous_line, next_line):
                if line not in interchange:
                    interchange.append(line)
            transfer_stations.append(TransferStation(station_name, interchange))

    return Path(
        station_names=names,
        station_numbers=numbers,
        edges=edges,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        lines_used=lines_used,
        transfer_stations=transfer_stations,
    )
