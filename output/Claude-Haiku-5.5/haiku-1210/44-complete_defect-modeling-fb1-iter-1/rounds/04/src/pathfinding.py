"""Path calculation: priority queue, path configuration and Dijkstra shortest path.

The search runs over states ``(station number, current line)`` so that line
changes (transfers) can be counted and constrained. Each relaxation uses a
binary heap, giving O((V+E) log V) behaviour for the label-setting search.
"""

import heapq
import itertools
from typing import Dict, List, Optional, Set, Tuple

try:
    from .models import Edge, Graph
except ImportError:
    from models import Edge, Graph

VALID_MODES = ("shortest_distance", "least_transfer", "comprehensive")

# Penalty (in meters of equivalent cost) per transfer, used by "comprehensive" mode.
TRANSFER_PENALTY_METERS = 1000.0
# Penalty (in meters of equivalent cost) for riding a line that is not preferred.
PREFERRED_LINE_PENALTY_METERS = 2000.0

State = Tuple[int, Optional[str]]


class PathNotFoundError(Exception):
    """Raised when no path exists to the requested station under the current settings."""


class MinPQ:
    """Min-priority queue implemented on top of a binary heap.

    Items are stored with a monotonically increasing sequence number so that
    arbitrary (non-comparable) items and equal keys are handled safely.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[object, int, object]] = []
        self._counter = itertools.count()

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def insert(self, key, item) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def del_min(self):
        """Remove and return a ``(key, item)`` pair with the smallest key."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers; riding other lines is penalized.
    """

    def __init__(self, mode: str = "shortest_distance", max_transfers: Optional[int] = None,
                 preferred_lines: Optional[List[str]] = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


def _make_key(mode: str, distance: float, transfers: int, penalty: float) -> tuple:
    """Build the priority key of a label according to the query mode."""
    if mode == "shortest_distance":
        return (distance + penalty, transfers)
    if mode == "least_transfer":
        return (transfers, distance + penalty)
    # comprehensive: distance plus a cost for every transfer
    return (distance + penalty + TRANSFER_PENALTY_METERS * transfers,)


class ShortestPath:
    """Dijkstra-based shortest path from a source station.

    After construction the search has been executed. ``dist_to`` contains an
    entry for every station in the graph: the distance in meters of the best
    path found, or ``float('inf')`` if the station is unreachable.
    Unreachable targets yield an empty path and a transfer count of -1.

    Attributes:
        dist_to: Mapping station number -> total distance in meters.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self._graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._transfers_to: Dict[int, int] = {}
        self._settled: Dict[int, State] = {}
        self._prev: Dict[State, Tuple[State, Edge]] = {}
        self._run()
        for vertex in self._graph.adjacency_list:
            self.dist_to.setdefault(vertex, float("inf"))
        self.dist_to.setdefault(self.source, 0.0)

    def _run(self) -> None:
        """Execute the label-setting Dijkstra search over (station, line) states."""
        mode = self.config.mode
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start: State = (self.source, None)
        # label: state -> (key, distance, transfers, preference penalty)
        labels: Dict[State, tuple] = {start: (_make_key(mode, 0.0, 0, 0.0), 0.0, 0, 0.0)}
        pq = MinPQ()
        pq.insert(labels[start][0], start)
        done: Set[State] = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in done:
                continue
            done.add(state)
            _, distance, transfers, penalty = labels[state]
            node, line = state

            # The first settled state of a station is its best label.
            if node not in self._settled:
                self._settled[node] = state
                self.dist_to[node] = distance
                self._transfers_to[node] = transfers

            for edge in self._graph.adjacent(node):
                neighbour = edge.other(node)
                if line is None or edge.line == line:
                    new_transfers = transfers
                else:
                    new_transfers = transfers + 1
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                new_distance = distance + edge.weight
                new_penalty = penalty
                if preferred and edge.line not in preferred:
                    new_penalty += PREFERRED_LINE_PENALTY_METERS

                next_state: State = (neighbour, edge.line)
                if next_state in done:
                    continue
                key = _make_key(mode, new_distance, new_transfers, new_penalty)
                existing = labels.get(next_state)
                if existing is None or key < existing[0]:
                    labels[next_state] = (key, new_distance, new_transfers, new_penalty)
                    self._prev[next_state] = (state, edge)
                    pq.insert(key, next_state)

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._settled

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list of
            station numbers from source to target and ``edges`` the traversed edges
            (``len(edges) == len(stations) - 1``). If the target is unreachable,
            both lists are empty.
        """
        if target not in self._settled:
            return [], []
        state = self._settled[target]
        stations = [state[0]]
        edges: List[Edge] = []
        while state in self._prev:
            previous_state, edge = self._prev[state]
            edges.append(edge)
            stations.append(previous_state[0])
            state = previous_state
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to ``target``.

        Returns -1 if the target is unreachable.
        """
        return self._transfers_to.get(target, -1)
