"""Path search on the subway graph.

Dijkstra's algorithm runs over search states ``(station, arriving line)``
(plus the transfer count when a transfer limit is configured). A binary-heap
priority queue (``MinPQ``) provides O((V+E) log V) behaviour.

Modes:

* ``shortest_distance``: minimise the total distance in meters.
* ``least_transfer``: minimise the number of transfers, then the distance.
* ``comprehensive``: minimise distance plus a fixed penalty per transfer.

A line preference adds a penalty to edges outside the preferred lines.
"""

import heapq
import itertools
from typing import Dict, Hashable, List, Optional, Set, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Graph, Route

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Lexicographic weight of one transfer in least-transfer mode (meters-equivalent).
LEXICOGRAPHIC_TRANSFER_WEIGHT = 1_000_000.0
# Distance-equivalent penalty per transfer in comprehensive mode (meters).
COMPREHENSIVE_TRANSFER_PENALTY = 3000.0
# Penalty added for each edge that is not on a preferred line (meters).
PREFERENCE_PENALTY = 500.0

StateKey = Tuple[int, Optional[str], int]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or ``None`` for no limit.
        preferred_lines: Lines preferred by the passenger (may be empty).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []


class MinPQ:
    """Binary min-heap priority queue (items with smallest priority come out first)."""

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, Hashable]] = []
        self._counter = itertools.count()

    def insert(self, item: Hashable, priority: float) -> None:
        """Insert an item with a priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def delete_min(self) -> Tuple[Hashable, float]:
        """Remove and return ``(item, priority)`` with the smallest priority."""
        priority, _, item = heapq.heappop(self._heap)
        return item, priority

    def is_empty(self) -> bool:
        """True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class _SearchState:
    """Best known label of a search state."""

    __slots__ = ("cost", "distance", "transfers", "prev", "edge")

    def __init__(
        self,
        cost: float,
        distance: float,
        transfers: int,
        prev: Optional[StateKey],
        edge: Optional[Edge],
    ) -> None:
        self.cost = cost
        self.distance = distance
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Single-source optimal path computation using Dijkstra's algorithm.

    Attributes:
        dist_to: Actual distance (meters) of the best path to each reachable station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        """Run the search from ``source``.

        Args:
            graph: The subway graph.
            source: Station number of the starting station. Stations without
                edges are simply unreachable from elsewhere.
            config: Query configuration; defaults to shortest-distance mode.
        """
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._states: Dict[StateKey, _SearchState] = {}
        self._best: Dict[int, StateKey] = {}
        self._run()

    def _edge_cost(self, edge: Edge, transfer_increment: int, preferred: Set[str]) -> float:
        """Search cost of traversing an edge in the configured mode."""
        cost = edge.distance
        if preferred and edge.line not in preferred:
            cost += PREFERENCE_PENALTY
        if transfer_increment:
            if self.config.mode == MODE_LEAST_TRANSFER:
                cost += transfer_increment * LEXICOGRAPHIC_TRANSFER_WEIGHT
            elif self.config.mode == MODE_COMPREHENSIVE:
                cost += transfer_increment * COMPREHENSIVE_TRANSFER_PENALTY
        return cost

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the search state space."""
        max_transfers = self.config.max_transfers
        track_transfers = max_transfers is not None
        preferred = set(self.config.preferred_lines)

        def make_key(node: int, line: Optional[str], transfers: int) -> StateKey:
            return (node, line, transfers if track_transfers else 0)

        start_key = make_key(self.source, None, 0)
        self._states[start_key] = _SearchState(0.0, 0.0, 0, None, None)
        queue = MinPQ()
        queue.insert(start_key, 0.0)
        settled: Set[StateKey] = set()

        while not queue.is_empty():
            key, _ = queue.delete_min()
            if key in settled:
                continue
            settled.add(key)
            node, line, _ = key
            state = self._states[key]

            for edge in self.graph.edges_from(node):
                increment = 1 if (line is not None and edge.line != line) else 0
                new_transfers = state.transfers + increment
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_key = make_key(edge.dest, edge.line, new_transfers)
                if new_key in settled:
                    continue
                new_cost = state.cost + self._edge_cost(edge, increment, preferred)
                existing = self._states.get(new_key)
                if existing is None or new_cost < existing.cost:
                    self._states[new_key] = _SearchState(
                        new_cost, state.distance + edge.distance, new_transfers, key, edge
                    )
                    queue.insert(new_key, new_cost)

        # Choose the cheapest state for every reachable station.
        for key, state in self._states.items():
            node = key[0]
            current = self._best.get(node)
            if current is None or state.cost < self._states[current].cost:
                self._best[node] = key
        for node, key in self._best.items():
            self.dist_to[node] = self._states[key].distance

    def has_path(self, target: int) -> bool:
        """True if ``target`` is reachable under the current constraints."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the optimal path from the source to ``target``.

        Returns:
            ``(stations, edges)`` in travel order: ``stations[0]`` is the source
            and ``stations[-1]`` is the target. ``edges[i]`` starts at
            ``stations[i]`` and ends at ``stations[i+1]``. For an unreachable
            target both lists are empty.
        """
        key = self._best.get(target)
        if key is None:
            return [], []
        stations: List[int] = []
        edges: List[Edge] = []
        current: Optional[StateKey] = key
        while current is not None:
            state = self._states[current]
            stations.append(current[0])
            if state.edge is None:
                break
            edges.append(state.edge)
            current = state.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Number of transfers on the optimal path to ``target`` (0 if unreachable)."""
        key = self._best.get(target)
        if key is None:
            return 0
        return self._states[key].transfers


def build_route(graph: Graph, shortest_path: ShortestPath, target: int) -> Route:
    """Create a :class:`Route` from a completed search.

    The route's station sequence and edges are stored in the end-to-start
    order required by the report format.

    Args:
        graph: The subway graph (for station names).
        shortest_path: A completed search from the starting station.
        target: Station number of the ending station.

    Returns:
        The route with distance, transfers, fare, time and line information.

    Raises:
        ValueError: If the target is unreachable.
    """
    travel_stations, travel_edges = shortest_path.path_with_edges(target)
    if not travel_stations:
        raise ValueError("no path exists to the target station")

    names = [graph.name_of(number) for number in reversed(travel_stations)]
    edges = list(reversed(travel_edges))
    total_distance = sum(edge.distance for edge in travel_edges)
    transfer_count = shortest_path.get_transfer_count(target)

    involved: List[str] = []
    for edge in travel_edges:
        if edge.line not in involved:
            involved.append(edge.line)

    transfers: List[Tuple[str, str, str]] = []
    for previous, following in zip(travel_edges, travel_edges[1:]):
        if previous.line != following.line:
            transfers.append((graph.name_of(previous.dest), previous.line, following.line))

    fare = Sum_money(total_distance)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    return Route(
        station_sequence=names,
        edges=edges,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time_minutes=estimated_time,
        involved_lines=involved,
        transfers=transfers,
    )
