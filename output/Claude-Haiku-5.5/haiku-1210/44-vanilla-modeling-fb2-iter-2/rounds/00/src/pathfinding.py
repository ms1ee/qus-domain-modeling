"""Path calculation: priority queue, Dijkstra's shortest path and route building.

The search runs Dijkstra's algorithm over states ``(station_number, current_line)``
so that line changes (transfers) can be counted and penalised. Three query
modes are supported:

* ``shortest_distance``: minimise total travelled distance.
* ``least_transfer``: minimise the number of transfers, then distance.
* ``comprehensive``: minimise a composite score of distance plus a fixed
  penalty per transfer.

``max_transfers`` prunes paths with too many transfers. ``preferred_lines``
adds a penalty to every segment that is not operated by a preferred line.
"""

from fare_calculator import calculate_estimated_time
from models import Route, Segment, Transfer

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1500.0
# Equivalent distance (meters) charged per segment not on a preferred line.
PREFERENCE_PENALTY_METERS = 500.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class MinPQ:
    """Binary min-heap priority queue.

    Entries are stored as ``(key, counter, value)`` triples. The insertion
    counter breaks ties so that values are never compared directly.
    Insert and delete-min run in O(log n).
    """

    def __init__(self):
        self.heap_array = []
        self._counter = 0

    @property
    def size(self):
        """Number of entries in the queue."""
        return len(self.heap_array)

    def is_empty(self):
        """Return True if the queue has no entries."""
        return not self.heap_array

    def _less(self, i, j):
        a = self.heap_array[i]
        b = self.heap_array[j]
        return (a[0], a[1]) < (b[0], b[1])

    def _swap(self, i, j):
        self.heap_array[i], self.heap_array[j] = self.heap_array[j], self.heap_array[i]

    def _swim(self, k):
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k):
        n = len(self.heap_array)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if not self._less(child, k):
                break
            self._swap(k, child)
            k = child

    def insert(self, key, value):
        """Insert ``value`` with priority ``key``."""
        self._counter += 1
        self.heap_array.append((key, self._counter, value))
        self._swim(len(self.heap_array) - 1)

    def min_key(self):
        """Return the smallest key without removing it."""
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        return self.heap_array[0][0]

    def del_min(self):
        """Remove and return ``(key, value)`` with the smallest key."""
        if self.is_empty():
            raise IndexError("Priority queue underflow")
        top = self.heap_array[0]
        last = self.heap_array.pop()
        if self.heap_array:
            self.heap_array[0] = last
            self._sink(0)
        return top[0], top[2]


class PathfindingConfig:
    """Query configuration.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Line names to prefer (list of str).
    """

    def __init__(self, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, preferred_lines=None):
        if mode not in MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(MODES)}")
        if max_transfers is not None and (not isinstance(max_transfers, int) or max_transfers < 0):
            raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra-based shortest path search from a single source station.

    Args:
        graph: A ``models.Graph`` instance.
        source: Station number of the starting station.
        config: Optional ``PathfindingConfig``; defaults to shortest distance.

    Attributes:
        dist_to: dict mapping station number -> travelled distance in meters
            along the best path found to that station.
        transfers_to: dict mapping station number -> transfer count of that path.
    """

    def __init__(self, graph, source, config=None):
        if not graph.has_node(source):
            raise PathNotFoundError(f"Source station {source} is not in the network")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self.transfers_to = {}
        self._best_key = {}
        self._info = {}
        self._edge_to = {}
        self._best_state = {}
        self._start_state = (source, None)
        self._run()

    def _cost_key(self, distance, transfers, penalty):
        """Build the comparable cost key for the configured mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return (distance + penalty,)
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        return (distance + TRANSFER_PENALTY_METERS * transfers + penalty,)

    def _run(self):
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = self._start_state
        self._info[start] = (0.0, 0, 0.0)
        self._best_key[start] = self._cost_key(0.0, 0, 0.0)

        pq = MinPQ()
        pq.insert(self._best_key[start], start)
        done = set()

        while not pq.is_empty():
            key, state = pq.del_min()
            if state in done:
                continue
            done.add(state)

            node, line = state
            distance, transfers, penalty = self._info[state]

            for edge in self.graph.neighbors(node):
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_distance = distance + edge.distance
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += PREFERENCE_PENALTY_METERS

                new_state = (edge.dest, edge.line)
                if new_state in done:
                    continue
                new_key = self._cost_key(new_distance, new_transfers, new_penalty)
                old_key = self._best_key.get(new_state)
                if old_key is None or new_key < old_key:
                    self._best_key[new_state] = new_key
                    self._info[new_state] = (new_distance, new_transfers, new_penalty)
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_key, new_state)

        for state, state_key in self._best_key.items():
            node = state[0]
            current = self._best_state.get(node)
            if current is None or state_key < self._best_key[current]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            distance, transfers, _ = self._info[state]
            self.dist_to[node] = distance
            self.transfers_to[node] = transfers

    def has_path_to(self, target):
        """Return True if ``target`` (station number) is reachable."""
        return target in self._best_state

    def path_with_edges(self, target):
        """Return the path to ``target`` as station numbers and traversed edges.

        Returns:
            tuple: ``(list[station number], list[Edge])``. The station list
            starts with the source and ends with ``target``; the edge list has
            one fewer element.

        Raises:
            PathNotFoundError: If ``target`` cannot be reached under the constraints.
        """
        state = self._best_state.get(target)
        if state is None:
            raise PathNotFoundError(f"No path found to station {target}")

        nodes = []
        edges = []
        current = state
        while current != self._start_state:
            previous, edge = self._edge_to[current]
            nodes.append(current[0])
            edges.append(edge)
            current = previous
        nodes.append(current[0])
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target):
        """Return the number of transfers on the best path to ``target``."""
        if target not in self.transfers_to:
            raise PathNotFoundError(f"No path found to station {target}")
        return self.transfers_to[target]


def make_route(shortest_path, target, number_to_name):
    """Build a ``models.Route`` for the path ending at ``target``.

    Args:
        shortest_path: A ``ShortestPath`` instance that already ran.
        target: Station number of the destination.
        number_to_name: dict mapping station number -> station name.

    Returns:
        Route: Route with station names, segments, transfers and estimates.
    """
    nodes, edges = shortest_path.path_with_edges(target)
    names = [number_to_name[node] for node in nodes]
    total_distance = sum(edge.distance for edge in edges)

    transfers = []
    segments = []
    if edges:
        current_line = edges[0].line
        current_stations = [names[0]]
        for index, edge in enumerate(edges):
            if edge.line != current_line:
                transfers.append(Transfer(names[index], current_line, edge.line))
                segments.append(Segment(current_line, current_stations))
                current_line = edge.line
                current_stations = [names[index]]
            current_stations.append(names[index + 1])
        segments.append(Segment(current_line, current_stations))

    transfer_count = len(transfers)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)
    return Route(
        station_sequence=names,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        transfers=transfers,
        segments=segments,
        edges=edges,
    )
