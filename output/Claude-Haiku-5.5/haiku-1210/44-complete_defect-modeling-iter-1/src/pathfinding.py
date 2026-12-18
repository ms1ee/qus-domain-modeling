"""Path calculation: indexed priority queue, configuration and Dijkstra search.

The shortest path search runs Dijkstra's algorithm over labelled states
``(station, line, transfers)``. Keeping the transfer count in the state makes
the ``max_transfers`` limit exact and lets the line of the last edge drive the
transfer detection at multi-line interchange stations.
"""
from __future__ import annotations

from typing import Optional

from fare_calculator import calculate_estimated_time
from models import Edge, Graph, Route

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters) charged per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS: float = 300.0
# Internal bound on transfers when no user limit is set (keeps the search finite).
DEFAULT_TRANSFER_CAP: int = 10


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class MinPQ:
    """Indexed binary min-heap priority queue with decrease-key support.

    Insertion, deletion of the minimum and decrease-key all run in O(log n),
    which gives Dijkstra's algorithm its O((V+E) log V) bound.
    """

    def __init__(self) -> None:
        self._keys: list = []
        self._priorities: list = []
        self._index: dict = {}

    @property
    def size(self) -> int:
        """Number of keys currently in the queue."""
        return len(self._keys)

    def is_empty(self) -> bool:
        """Return True if the queue holds no keys."""
        return not self._keys

    def contains(self, key) -> bool:
        """Return True if ``key`` is currently in the queue."""
        return key in self._index

    def insert(self, key, priority) -> None:
        """Insert a key with the given priority."""
        if key in self._index:
            raise KeyError(f"Key already in queue: {key!r}")
        self._keys.append(key)
        self._priorities.append(priority)
        self._index[key] = len(self._keys) - 1
        self._swim(len(self._keys) - 1)

    def decrease_key(self, key, priority) -> bool:
        """Lower the priority of a queued key. Returns True if it changed."""
        position = self._index[key]
        if not priority < self._priorities[position]:
            return False
        self._priorities[position] = priority
        self._swim(position)
        return True

    def min_key(self):
        """Return the key with the smallest priority without removing it."""
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        return self._keys[0]

    def min_priority(self):
        """Return the smallest priority in the queue."""
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        return self._priorities[0]

    def del_min(self):
        """Remove and return the key with the smallest priority."""
        if self.is_empty():
            raise IndexError("Priority queue is empty")
        key = self._keys[0]
        last = len(self._keys) - 1
        self._swap(0, last)
        self._keys.pop()
        self._priorities.pop()
        del self._index[key]
        if self._keys:
            self._sink(0)
        return key

    # ----- heap helpers ------------------------------------------------------
    def _less(self, i: int, j: int) -> bool:
        return self._priorities[i] < self._priorities[j]

    def _swap(self, i: int, j: int) -> None:
        self._keys[i], self._keys[j] = self._keys[j], self._keys[i]
        self._priorities[i], self._priorities[j] = self._priorities[j], self._priorities[i]
        self._index[self._keys[i]] = i
        self._index[self._keys[j]] = j

    def _swim(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if not self._less(k, parent):
                break
            self._swap(k, parent)
            k = parent

    def _sink(self, k: int) -> None:
        n = len(self._keys)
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


class PathfindingConfig:
    """Options that control how the shortest path is searched.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines preferred when routes are otherwise tied.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}'. Valid modes: {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode: str = mode
        self.max_transfers: Optional[int] = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines) if preferred_lines else []


# A search state: (station number, line of last edge or None, transfers so far).
State = tuple


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    The cost of a state is a tuple compared lexicographically:

    * ``shortest_distance``: (distance, transfers, non-preferred edges)
    * ``least_transfer``: (transfers, distance, non-preferred edges)
    * ``comprehensive``: (distance + penalty * transfers, distance, non-preferred edges)

    Every component is non-negative and additive, so Dijkstra's algorithm
    remains correct.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.algorithm: str = "dijkstra"
        self.dist_to: dict[int, float] = {}

        self._cost: dict[State, tuple] = {}
        self._dist_meters: dict[State, float] = {}
        self._predecessor: dict[State, tuple] = {}
        self._best_state: dict[int, State] = {}
        self._run()

    # ----- public API --------------------------------------------------------
    def is_reachable(self, target: int) -> bool:
        """Return True if ``target`` can be reached under the configuration."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Returns empty lists if the target is unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        stations = [target]
        edges: list[Edge] = []
        while state in self._predecessor:
            previous, edge = self._predecessor[state]
            edges.append(edge)
            stations.append(previous[0])
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to ``target``."""
        if target not in self._best_state:
            return 0
        return self._best_state[target][2]

    # ----- internals ---------------------------------------------------------
    def _increment(self, edge: Edge, transfer_step: int) -> tuple:
        """Cost increment contributed by traversing ``edge``."""
        distance = edge.weight
        non_preferred = 0
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            non_preferred = 1
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfer_step, distance, non_preferred)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_METERS * transfer_step, distance, non_preferred)
        return (distance, transfer_step, non_preferred)

    def _run(self) -> None:
        limit = self.config.max_transfers
        cap = limit if limit is not None else DEFAULT_TRANSFER_CAP

        start: State = (self.source, None, 0)
        zero = (0.0, 0, 0)
        self._cost[start] = zero
        self._dist_meters[start] = 0.0

        queue = MinPQ()
        queue.insert(start, zero)
        settled: set[State] = set()

        while not queue.is_empty():
            state = queue.del_min()
            settled.add(state)
            station, line, transfers = state
            base_cost = self._cost[state]

            for edge in self.graph.adjacent(station):
                transfer_step = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + transfer_step
                if new_transfers > cap:
                    continue
                next_state: State = (edge.dest, edge.line, new_transfers)
                if next_state in settled:
                    continue
                increment = self._increment(edge, transfer_step)
                new_cost = tuple(a + b for a, b in zip(base_cost, increment))
                old_cost = self._cost.get(next_state)
                if old_cost is None or new_cost < old_cost:
                    self._cost[next_state] = new_cost
                    self._dist_meters[next_state] = self._dist_meters[state] + edge.weight
                    self._predecessor[next_state] = (state, edge)
                    if queue.contains(next_state):
                        queue.decrease_key(next_state, new_cost)
                    else:
                        queue.insert(next_state, new_cost)

        # Pick the best state for every station according to the mode's cost.
        for state, cost in self._cost.items():
            station = state[0]
            current = self._best_state.get(station)
            if current is None or cost < self._cost[current]:
                self._best_state[station] = state
        for station, state in self._best_state.items():
            self.dist_to[station] = self._dist_meters[state]


def find_route(data, start_name: str, end_name: str, config: Optional[PathfindingConfig] = None) -> Route:
    """Compute the best route between two stations.

    Args:
        data: Object exposing ``graph``, ``station_to_number`` and
            ``number_to_station`` (a ``DataManager`` instance).
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: Path search configuration.

    Returns:
        A ``Route`` describing the path.

    Raises:
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    try:
        source = data.station_to_number[start_name]
        target = data.station_to_number[end_name]
    except KeyError as exc:
        raise PathNotFoundError(f"Station '{exc.args[0]}' does not exist") from exc

    search = ShortestPath(data.graph, source, config)
    if not search.is_reachable(target):
        if config.max_transfers is not None:
            raise PathNotFoundError(
                f"No route found from '{start_name}' to '{end_name}' "
                f"within {config.max_transfers} transfer(s)"
            )
        raise PathNotFoundError(f"No route found from '{start_name}' to '{end_name}'")

    numbers, edges = search.path_with_edges(target)
    names = [data.number_to_station[number] for number in numbers]
    total_distance = search.dist_to[target]
    transfers = search.get_transfer_count(target)

    involved: list[str] = []
    for edge in edges:
        if edge.line not in involved:
            involved.append(edge.line)

    return Route(
        station_sequence=names,
        total_distance_meters=float(total_distance),
        transfer_count=transfers,
        estimated_time_minutes=calculate_estimated_time(total_distance, transfers),
        involved_lines=involved,
        edges=list(edges),
    )
