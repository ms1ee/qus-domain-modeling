"""Shortest-path computation using Dijkstra's algorithm with a binary heap.

Search states are pairs ``(station, line)`` where ``line`` is the line used to
arrive at the station. This allows the algorithm to count transfers (a change
of line between consecutive edges) and to enforce ``max_transfers``.

Cost functions per mode:
    shortest_distance : distance + preference penalty
    least_transfer    : (transfers, distance + preference penalty)
    comprehensive     : distance + TRANSFER_PENALTY_METERS * transfers + penalty
"""

import heapq
import itertools
from typing import Dict, List, Optional, Tuple, Union

from models import Edge, Graph

VALID_MODES: Tuple[str, ...] = ("shortest_distance", "least_transfer", "comprehensive")

# Equivalent distance charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_METERS: float = 1000.0
# Equivalent distance charged for each edge off the preferred lines.
LINE_PREFERENCE_PENALTY_METERS: float = 500.0

State = Tuple[int, Optional[str]]
Cost = Union[float, Tuple[int, float]]


class MinPQ:
    """Min priority queue backed by ``heapq`` (binary heap).

    Insert and delete-min are O(log n). A monotonically increasing counter is
    used as a tie-breaker so items themselves never need to be comparable.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[Cost, int, State]] = []
        self._counter = itertools.count()

    @property
    def size(self) -> int:
        """Number of items currently in the queue."""
        return len(self._heap)

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return not self._heap

    def insert(self, key: Cost, item: State) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def min_key(self) -> Cost:
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        return self._heap[0][0]

    def del_min(self) -> Tuple[Cost, State]:
        """Remove and return ``(key, item)`` with the smallest key."""
        if not self._heap:
            raise IndexError("MinPQ is empty")
        key, _, item = heapq.heappop(self._heap)
        return key, item


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for unlimited.
        preferred_lines: Lines that are preferred; other lines are penalized.
    """

    def __init__(
        self,
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}'")
        if max_transfers is not None and max_transfers < 0:
            raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines or [])


class ShortestPath:
    """Single-source shortest paths over a ``Graph`` using Dijkstra's algorithm.

    After construction the search has been executed. Results:
        dist_to: station number -> travelled distance (meters) on the chosen path.
        path_with_edges(target): station sequence and edges of the chosen path.
        get_transfer_count(target): number of line changes on the chosen path.

    Time complexity: O((V + E) log V) with the binary-heap priority queue
    (states are (station, line) pairs, so the bound is scaled by the number
    of distinct lines per station, which is small in practice).
    """

    algorithm: str = "Dijkstra"
    weightType: str = "distance_meters"

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_node(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._node_best: Dict[int, State] = {}
        self._state_info: Dict[State, Tuple[float, int, float]] = {}
        self._parent: Dict[State, Tuple[State, Edge]] = {}
        self._run()

    # -- cost model ----------------------------------------------------------

    def _cost(self, distance: float, transfers: int, penalty: float) -> Cost:
        """Compute the priority key of a search state according to the mode."""
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, distance + penalty)
        if mode == "comprehensive":
            return distance + TRANSFER_PENALTY_METERS * transfers + penalty
        return distance + penalty

    # -- search --------------------------------------------------------------

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start: State = (self.source, None)
        self._state_info[start] = (0.0, 0, 0.0)
        best_cost: Dict[State, Cost] = {start: self._cost(0.0, 0, 0.0)}

        pq = MinPQ()
        pq.insert(best_cost[start], start)
        settled: set = set()

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line = state
            dist, transfers, penalty = self._state_info[state]

            # The first settled state of a station is its cheapest arrival.
            if node not in self._node_best:
                self._node_best[node] = state
                self.dist_to[node] = dist

            for edge in self.graph.neighbors(node):
                # Changing line between consecutive edges counts as a transfer.
                is_transfer = line is not None and edge.line != line
                new_transfers = transfers + (1 if is_transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                next_state: State = (edge.dest, edge.line)
                if next_state in settled:
                    continue

                new_dist = dist + edge.weight
                off_preference = bool(preferred) and edge.line not in preferred
                new_penalty = penalty + (LINE_PREFERENCE_PENALTY_METERS if off_preference else 0.0)
                cost = self._cost(new_dist, new_transfers, new_penalty)

                old_cost = best_cost.get(next_state)
                if old_cost is None or cost < old_cost:
                    best_cost[next_state] = cost
                    self._state_info[next_state] = (new_dist, new_transfers, new_penalty)
                    self._parent[next_state] = (state, edge)
                    pq.insert(cost, next_state)

    # -- queries -------------------------------------------------------------

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source."""
        return target in self._node_best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the path from source to target.

        Returns:
            ``(stations, edges)`` where ``stations`` starts with the source and
            ``edges[i]`` connects ``stations[i]`` to ``stations[i + 1]``.
            Both lists are empty if the target is unreachable.
        """
        if target not in self._node_best:
            return [], []
        state = self._node_best[target]
        edges: List[Edge] = []
        while state in self._parent:
            previous, edge = self._parent[state]
            edges.append(edge)
            state = previous
        edges.reverse()
        stations = [self.source] + [edge.dest for edge in edges]
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of transfers on the path to ``target`` (0 if unreachable)."""
        if target not in self._node_best:
            return 0
        return self._state_info[self._node_best[target]][1]
