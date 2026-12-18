"""
Path calculation module.

Implements Dijkstra's shortest path algorithm on the subway graph with
station-line states, so that line changes (transfers) can be counted and
limited. The priority queue is a binary heap (``MinPQ``), giving
O((V+E) log V) behaviour.

Modes:
    shortest_distance: minimise total distance in meters (default).
    least_transfer:    minimise transfers first, distance as tie-breaker.
    comprehensive:     minimise distance plus a fixed penalty per transfer.

Line preference is a soft constraint: edges on lines outside the preferred
list receive an extra penalty, so preferred lines are chosen when reasonable.
"""

import heapq
import itertools
from typing import Dict, Hashable, List, Optional, Sequence, Tuple

from fare_calculator import calculate_estimated_time
from models import Edge, Graph, Route

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")
DEFAULT_MODE = "shortest_distance"

# Cost added per transfer, expressed in meter-equivalents.
TRANSFER_PENALTY_METERS = {
    "shortest_distance": 0.0,
    "least_transfer": 1_000_000.0,
    "comprehensive": 2_000.0,
}

# Extra cost per edge that is not on a preferred line.
LINE_PREFERENCE_PENALTY_METERS = 300.0


class NoPathError(Exception):
    """Raised when no route satisfies the query constraints."""


class PathfindingConfig:
    """
    Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: List of preferred line names (may be empty).
    """

    def __init__(
        self,
        mode: str = DEFAULT_MODE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer or None")
            if max_transfers < 0:
                raise ValueError("max_transfers must not be negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class MinPQ:
    """
    Min-priority queue backed by a binary heap (``heapq``).

    Items with equal priority are popped in insertion order.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[float, int, Hashable]] = []
        self._counter = itertools.count()

    def push(self, priority: float, item: Hashable) -> None:
        """Insert an item with the given priority."""
        heapq.heappush(self._heap, (priority, next(self._counter), item))

    def pop(self) -> Tuple[float, Hashable]:
        """Remove and return the (priority, item) pair with the smallest priority."""
        priority, _, item = heapq.heappop(self._heap)
        return priority, item

    def peek(self) -> Tuple[float, Hashable]:
        """Return the (priority, item) pair with the smallest priority without removing it."""
        priority, _, item = self._heap[0]
        return priority, item

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class _Label:
    """Best known label of a (station, arrival line) state."""

    __slots__ = ("cost", "dist", "transfers", "prev", "edge")

    def __init__(
        self,
        cost: float,
        dist: float,
        transfers: int,
        prev: Optional[Tuple[int, Optional[str]]],
        edge: Optional[Edge],
    ) -> None:
        self.cost = cost
        self.dist = dist
        self.transfers = transfers
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """
    Single-source shortest path computation using Dijkstra's algorithm.

    The search runs over states ``(station number, arrival line)`` so that a
    change of line at a station is detected as a transfer. Results are computed
    eagerly in the constructor.

    Attributes:
        dist_to: Mapping station number -> real distance in meters along the
            selected route to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._labels: Dict[Tuple[int, Optional[str]], _Label] = {}
        self._best_state: Dict[int, Tuple[int, Optional[str]]] = {}
        self._run()

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)
        transfer_penalty = TRANSFER_PENALTY_METERS[self.config.mode]

        start = (self.source, None)
        self._labels[start] = _Label(0.0, 0.0, 0, None, None)
        pq = MinPQ()
        pq.push(0.0, start)
        settled = set()

        while not pq.is_empty():
            _, state = pq.pop()
            if state in settled:
                continue
            settled.add(state)
            node, arrival_line = state
            label = self._labels[state]

            for edge in self.graph.adjacent(node):
                extra_transfer = 1 if (arrival_line is not None and arrival_line != edge.line) else 0
                transfers = label.transfers + extra_transfer
                if max_transfers is not None and transfers > max_transfers:
                    continue
                next_state = (edge.dest, edge.line)
                if next_state in settled:
                    continue

                step = edge.weight + transfer_penalty * extra_transfer
                if preferred and edge.line not in preferred:
                    step += LINE_PREFERENCE_PENALTY_METERS
                new_cost = label.cost + step

                old = self._labels.get(next_state)
                if old is None or new_cost < old.cost:
                    self._labels[next_state] = _Label(
                        new_cost, label.dist + edge.weight, transfers, state, edge
                    )
                    pq.push(new_cost, next_state)

        # Choose the best state for each station (lowest cost).
        for state in settled:
            node = state[0]
            current = self._best_state.get(node)
            if current is None or self._labels[state].cost < self._labels[current].cost:
                self._best_state[node] = state
        for node, state in self._best_state.items():
            self.dist_to[node] = self._labels[state].dist

    def has_path_to(self, target: int) -> bool:
        """Return True if the target station is reachable under the constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """
        Reconstruct the path to the target by backtracking.

        Returns:
            A tuple (station numbers, edges) in journey order: the first station
            is the source and the last is the target; there is one edge fewer
            than stations.

        Raises:
            NoPathError: If the target is unreachable.
        """
        state = self._best_state.get(target)
        if state is None:
            raise NoPathError(f"No path found to station number {target}")
        nodes: List[int] = []
        edges: List[Edge] = []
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

    def get_transfer_count(self, target: int) -> int:
        """Return the number of transfers on the selected route to the target."""
        state = self._best_state.get(target)
        if state is None:
            raise NoPathError(f"No path found to station number {target}")
        return self._labels[state].transfers


class PathFinder:
    """
    High-level path finder producing :class:`models.Route` objects.

    Attributes:
        algorithm: Name of the algorithm used.
        weight_type: Description of the edge weight.
    """

    algorithm = "Dijkstra"
    weight_type = "distance_meters"

    def __init__(self, graph: Graph) -> None:
        self.graph = graph

    def find_route(
        self, source: int, target: int, config: Optional[PathfindingConfig] = None
    ) -> Route:
        """
        Compute the route between two station numbers.

        Raises:
            NoPathError: If no route satisfies the constraints.
        """
        config = config or PathfindingConfig()
        shortest = ShortestPath(self.graph, source, config)
        nodes, edges = shortest.path_with_edges(target)
        transfer_count = shortest.get_transfer_count(target)

        names = [self.graph.name_of(n) for n in nodes]

        lines: List[str] = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        transfer_stations: List[str] = []
        for index in range(1, len(edges)):
            if edges[index - 1].line != edges[index].line:
                transfer_stations.append(names[index])

        total_distance = sum(edge.weight for edge in edges)
        estimated = calculate_estimated_time(total_distance, transfer_count)

        return Route(
            station_numbers=nodes,
            station_names=names,
            edges=edges,
            total_distance_meters=total_distance,
            transfer_count=transfer_count,
            transfer_stations=transfer_stations,
            lines=lines,
            estimated_time_minutes=estimated,
        )
