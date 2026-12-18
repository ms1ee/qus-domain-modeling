"""Path calculation: priority queue, Dijkstra-based shortest path search.

Dijkstra's algorithm runs over states ``(station, arriving_line)`` so that
line changes (transfers) can be counted exactly. Each relaxation uses a
binary heap (``MinPQ``), giving O((V+E) log V) behaviour over the
state graph.
"""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field
from typing import Optional

from .models import Edge, Graph, Path, SubwayNetwork

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Composite-score weight: each transfer is treated as this many meters of travel
# in comprehensive mode (roughly the time cost of a transfer).
TRANSFER_PENALTY_METERS = 1000.0
# Soft penalty for travelling on a line other than the preferred one.
PREFERENCE_PENALTY_METERS = 300.0


class MinPQ:
    """Min-priority queue implemented on top of a binary heap.

    Items are ordered by key; a monotonically increasing counter breaks
    ties so that arbitrary items never need to be compared directly.
    """

    def __init__(self) -> None:
        self._heap: list[tuple[object, int, object]] = []
        self._counter = itertools.count()

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def __len__(self) -> int:
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def insert(self, key, item) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min_key(self):
        """Return the smallest key without removing it.

        Raises:
            IndexError: If the queue is empty.
        """
        return self._heap[0][0]

    def del_min(self):
        """Remove and return ``(key, item)`` with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        key, _, item = heapq.heappop(self._heap)
        return key, item


@dataclass
class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines that are preferred; other lines are penalised.
    """

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{self.mode}'")
        if self.max_transfers is not None and self.max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.preferred_lines = list(self.preferred_lines or [])


@dataclass
class _Label:
    """Best known label for a search state."""

    score: tuple
    transfers: int
    meters: float
    penalty: float
    prev: Optional[tuple]
    edge: Optional[Edge]


class ShortestPath:
    """Dijkstra shortest-path search from a source station.

    Attributes:
        graph: The graph searched.
        source: Source station number.
        config: Pathfinding configuration.
        algorithm: Name of the algorithm used.
        dist_to: Mapping from reachable station number to the physical
            distance in meters of the best path under the configured mode.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source vertex {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.algorithm = "Dijkstra"
        self.dist_to: dict[int, float] = {}
        self._labels: dict[tuple, _Label] = {}
        self._best_state: dict[int, tuple] = {}
        self._run()

    def _score(self, meters: float, transfers: int, penalty: float) -> tuple:
        """Build the comparison key for a label according to the mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (float(transfers), meters + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (meters + penalty + TRANSFER_PENALTY_METERS * transfers, float(transfers))
        return (meters + penalty, float(transfers))

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers
        start = (self.source, None)
        self._labels[start] = _Label(
            score=self._score(0.0, 0, 0.0),
            transfers=0,
            meters=0.0,
            penalty=0.0,
            prev=None,
            edge=None,
        )
        queue = MinPQ()
        queue.insert(self._labels[start].score, start)
        settled: set[tuple] = set()

        while not queue.is_empty():
            _, state = queue.del_min()
            if state in settled:
                continue
            settled.add(state)
            vertex, line = state
            label = self._labels[state]
            for edge in self.graph.adjacent(vertex):
                nxt = edge.other(vertex)
                next_state = (nxt, edge.line)
                if next_state in settled:
                    continue
                transfers = label.transfers
                if line is not None and edge.line != line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                penalty = label.penalty
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_METERS
                meters = label.meters + edge.distance
                score = self._score(meters, transfers, penalty)
                old = self._labels.get(next_state)
                if old is None or score < old.score:
                    self._labels[next_state] = _Label(
                        score=score,
                        transfers=transfers,
                        meters=meters,
                        penalty=penalty,
                        prev=state,
                        edge=edge,
                    )
                    queue.insert(score, next_state)

        # Pick the best label per station and expose distances.
        for state, label in self._labels.items():
            vertex = state[0]
            best = self._best_state.get(vertex)
            if best is None or label.score < self._labels[best].score:
                self._best_state[vertex] = state
        for vertex, state in self._best_state.items():
            self.dist_to[vertex] = self._labels[state].meters

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station numbers and edges of the best path to ``target``.

        Returns:
            ``(stations, edges)`` where ``stations`` starts with the source and
            ends with ``target``. Returns ``([], [])`` if unreachable.
        """
        if target not in self._best_state:
            return [], []
        state = self._best_state[target]
        label = self._labels[state]
        stations = [target]
        edges: list[Edge] = []
        while label.edge is not None:
            edges.append(label.edge)
            state = label.prev
            stations.append(state[0])
            label = self._labels[state]
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to ``target``.

        Raises:
            ValueError: If ``target`` is unreachable.
        """
        if target not in self._best_state:
            raise ValueError(f"Vertex {target} is unreachable from the source")
        return self._labels[self._best_state[target]].transfers


def find_route(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: Optional[PathfindingConfig] = None,
) -> Optional[Path]:
    """Compute the route between two stations given by official names.

    Returns:
        A ``Path`` describing the route, or None if no route satisfies the
        configuration (for example because of the transfer limit).
    """
    config = config or PathfindingConfig()
    source = network.station_number(start)
    target = network.station_number(end)
    search = ShortestPath(network.graph, source, config)
    if not search.has_path_to(target):
        return None
    numbers, edges = search.path_with_edges(target)
    names = [network.station_name(number) for number in numbers]

    transfer_stations: list[str] = []
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            transfer_stations.append(names[index])

    involved_lines: list[str] = []
    for edge in edges:
        if edge.line not in involved_lines:
            involved_lines.append(edge.line)

    return Path(
        station_sequence=names,
        total_distance_meters=sum(edge.distance for edge in edges),
        transfer_count=search.get_transfer_count(target),
        involved_lines=involved_lines,
        edges=edges,
        transfer_stations=transfer_stations,
    )
