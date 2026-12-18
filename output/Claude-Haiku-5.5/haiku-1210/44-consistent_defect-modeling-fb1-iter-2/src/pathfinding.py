"""Path calculation: indexed min-priority queue, configuration, and Dijkstra search.

The search runs over states (station number, arrival line). This allows
transfers (line changes) to be counted and optimised exactly while the
public results are still reported per station.
"""

from __future__ import annotations

from typing import Dict, Hashable, List, Optional, Sequence, Tuple

try:
    from .fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER
    from .models import Edge, Graph, PathNotFoundError, Route, StationNotFoundError
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from fare_calculator import MINUTES_PER_KM, MINUTES_PER_TRANSFER
    from models import Edge, Graph, PathNotFoundError, Route, StationNotFoundError

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Lexicographic weight of one transfer in least_transfer mode (dominates distance).
TRANSFER_LEXICOGRAPHIC_WEIGHT = 1e9
# Composite-score weight of one transfer in comprehensive mode, expressed in meters
# (about 5 minutes of travel time at 1.5 minutes per kilometer).
TRANSFER_PENALTY_METERS = MINUTES_PER_TRANSFER / MINUTES_PER_KM * 1000.0
# Extra cost of riding a line that is not in the passenger's line preference.
PREFERENCE_PENALTY_METERS = 500.0

State = Tuple[int, Optional[str]]


class MinPQ:
    """Indexed binary min-heap.

    Items must be hashable and unique. Each item carries a priority; the heap
    supports insert, decrease_key and del_min in O(log n). Used to implement
    Dijkstra's algorithm in O((V+E) log V).
    """

    def __init__(self) -> None:
        self._heap: List[Hashable] = []
        self._priority: Dict[Hashable, float] = {}
        self._position: Dict[Hashable, int] = {}

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True when the queue holds no items."""
        return not self._heap

    def contains(self, item: Hashable) -> bool:
        """Return True if ``item`` is currently queued."""
        return item in self._position

    def insert(self, item: Hashable, priority: float) -> None:
        """Insert a new item with the given priority."""
        if item in self._position:
            raise ValueError("item is already in the priority queue")
        self._priority[item] = priority
        self._heap.append(item)
        self._position[item] = len(self._heap) - 1
        self._sift_up(len(self._heap) - 1)

    def decrease_key(self, item: Hashable, priority: float) -> None:
        """Lower the priority of a queued item."""
        if item not in self._position:
            raise KeyError("item is not in the priority queue")
        if priority > self._priority[item]:
            raise ValueError("new priority must not be larger than the current one")
        self._priority[item] = priority
        self._sift_up(self._position[item])

    def min(self) -> Hashable:
        """Return the item with the smallest priority without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0]

    def del_min(self) -> Hashable:
        """Remove and return the item with the smallest priority."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        top = self._heap[0]
        last = self._heap.pop()
        del self._position[top]
        del self._priority[top]
        if self._heap:
            self._heap[0] = last
            self._position[last] = 0
            self._sift_down(0)
        return top

    def _less(self, i: int, j: int) -> bool:
        return self._priority[self._heap[i]] < self._priority[self._heap[j]]

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]
        self._position[self._heap[i]] = i
        self._position[self._heap[j]] = j

    def _sift_up(self, k: int) -> None:
        while k > 0:
            parent = (k - 1) // 2
            if self._less(k, parent):
                self._swap(k, parent)
                k = parent
            else:
                break

    def _sift_down(self, k: int) -> None:
        n = len(self._heap)
        while True:
            child = 2 * k + 1
            if child >= n:
                break
            if child + 1 < n and self._less(child + 1, child):
                child += 1
            if self._less(child, k):
                self._swap(child, k)
                k = child
            else:
                break


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of 'shortest_distance' (default), 'least_transfer', 'comprehensive'.
        max_transfers: maximum allowed line changes, or None for no limit.
        preferred_lines: lines the passenger prefers; riding other lines is penalised.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class ShortestPath:
    """Dijkstra single-source search over (station, line) states.

    Attributes:
        dist_to: station number -> travelled distance (meters) of the best path.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._cost: Dict[State, float] = {}
        self._info: Dict[State, Tuple[float, int]] = {}  # state -> (distance, transfers)
        self._edge_to: Dict[State, Tuple[State, Edge]] = {}
        self._best: Dict[int, State] = {}
        self._run()

    def _step_cost(self, edge: Edge, increment: int) -> float:
        """Cost of traversing ``edge`` under the configured mode."""
        mode = self.config.mode
        if mode == MODE_SHORTEST_DISTANCE:
            return float(edge.distance)
        if mode == MODE_LEAST_TRANSFER:
            cost = increment * TRANSFER_LEXICOGRAPHIC_WEIGHT + edge.distance
        else:  # comprehensive composite score
            cost = edge.distance + increment * TRANSFER_PENALTY_METERS
        if self.config.preferred_lines and edge.line not in self.config.preferred_lines:
            cost += PREFERENCE_PENALTY_METERS
        return float(cost)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm with the indexed priority queue."""
        start: State = (self.source, None)
        self._cost[start] = 0.0
        self._info[start] = (0.0, 0)
        pq = MinPQ()
        pq.insert(start, 0.0)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            state = pq.del_min()
            settled.add(state)
            station, line = state
            cost = self._cost[state]
            distance, transfers = self._info[state]

            for edge in self.graph.get_edges(station):
                increment = 1 if (line is not None and edge.line != line) else 0
                new_transfers = transfers + increment
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                nstate: State = (edge.dest, edge.line)
                if nstate in settled:
                    continue
                new_cost = cost + self._step_cost(edge, increment)
                old_cost = self._cost.get(nstate)
                if old_cost is None or new_cost < old_cost:
                    self._cost[nstate] = new_cost
                    self._info[nstate] = (distance + edge.distance, new_transfers)
                    self._edge_to[nstate] = (state, edge)
                    if pq.contains(nstate):
                        pq.decrease_key(nstate, new_cost)
                    else:
                        pq.insert(nstate, new_cost)

        # Pick the best arrival state for every reachable station.
        for state, cost in self._cost.items():
            station = state[0]
            if station not in self._best or cost < self._cost[self._best[station]]:
                self._best[station] = state
        self.dist_to = {st: self._info[state][0] for st, state in self._best.items()}

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Returns two empty lists when the target is unreachable.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        stations = [target]
        edges: List[Edge] = []
        while state in self._edge_to:
            previous, edge = self._edge_to[state]
            edges.append(edge)
            stations.append(previous[0])
            state = previous
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to ``target``."""
        if target not in self._best:
            raise ValueError(f"station {target} is unreachable from the source")
        return self._info[self._best[target]][1]


def count_line_changes(edges: Sequence[Edge]) -> int:
    """Count the line changes along a sequence of edges."""
    return sum(1 for i in range(1, len(edges)) if edges[i - 1].line != edges[i].line)


def compute_route(
    graph: Graph,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> Route:
    """Compute the route between two stations by name.

    Raises:
        StationNotFoundError: if a station name is unknown.
        PathNotFoundError: if no route satisfies the constraints.
        ValueError: if start and end are the same station.
    """
    config = config or PathfindingConfig()
    start = graph.number_of(start_name)
    end = graph.number_of(end_name)
    if start == end:
        raise ValueError("starting station cannot be the same as the ending station")

    search = ShortestPath(graph, start, config)
    if not search.has_path_to(end):
        message = f"no path found from '{start_name}' to '{end_name}'"
        if config.max_transfers is not None:
            message += f" within {config.max_transfers} transfer(s)"
        raise PathNotFoundError(message)

    numbers, edges = search.path_with_edges(end)
    names = [graph.name_of(number) for number in numbers]
    total = float(sum(edge.distance for edge in edges))
    return Route(
        station_sequence=names,
        edges=edges,
        total_distance_meters=total,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=", ".join(config.preferred_lines),
        transfer_count=count_line_changes(edges),
    )
