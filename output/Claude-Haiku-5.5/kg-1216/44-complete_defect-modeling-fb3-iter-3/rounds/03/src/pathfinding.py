"""Shortest-path computation with Dijkstra's algorithm over the subway graph.

The search runs over states (station, arriving line). This allows transfer
counting, maximum-transfer limits and line preferences to be handled exactly
while still producing shortest paths.

Optimization: a binary-heap priority queue (MinPQ) gives O((V+E) log V) time.
"""

import heapq
import itertools
from typing import Optional

from src.models import Edge, Graph

# Extra cost (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 500.0
# Extra cost (meters) added for each edge on a non-preferred line.
PREFERENCE_PENALTY_M = 1000.0

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)


class MinPQ:
    """Min priority queue implemented on top of a binary heap.

    Items are inserted with a comparable key. Ties are broken by insertion
    order so that items themselves never need to be comparable.

    Attributes:
        size: number of items currently stored.
    """

    def __init__(self):
        self._heap = []
        self._counter = itertools.count()
        self.size = 0

    def insert(self, key, item) -> None:
        """Insert an item with the given priority key."""
        heapq.heappush(self._heap, (key, next(self._counter), item))
        self.size += 1

    def del_min(self):
        """Remove and return the item with the smallest key.

        Raises:
            IndexError: If the queue is empty.
        """
        if not self._heap:
            raise IndexError("priority queue is empty")
        _, _, item = heapq.heappop(self._heap)
        self.size -= 1
        return item

    def min_key(self):
        """Return the smallest key without removing it."""
        if not self._heap:
            raise IndexError("priority queue is empty")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        """Return True if the queue holds no items."""
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed number of transfers, or None for no limit.
        preferred_lines: list of line names that are preferred (others are penalized).
    """

    def __init__(self, mode: str = MODE_SHORTEST_DISTANCE, max_transfers: Optional[int] = None,
                 preferred_lines=None):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])


class _SearchState:
    """A labelled search node: a station reached by a given line with accumulated costs."""

    __slots__ = ("station", "line", "parent", "edge", "distance", "transfers", "penalty", "key")

    def __init__(self, station, line, parent, edge, distance, transfers, penalty, key):
        self.station = station
        self.line = line
        self.parent = parent
        self.edge = edge
        self.distance = distance
        self.transfers = transfers
        self.penalty = penalty
        self.key = key


class ShortestPath:
    """Dijkstra's shortest-path computation from a single source station.

    Attributes:
        graph: the Graph being searched.
        source: station number of the start station.
        config: PathfindingConfig in effect.
        dist_to: dict mapping station number -> actual distance (meters) of the best path.
    """

    def __init__(self, graph: Graph, source: str, config: Optional[PathfindingConfig] = None):
        if not graph.has_vertex(source):
            raise ValueError(f"unknown source station number '{source}'")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to = {}
        self._best = {}  # station number -> best _SearchState reaching it
        self._run()

    def _key(self, distance: float, transfers: int, penalty: float) -> tuple:
        """Compute the priority key of a state according to the query mode."""
        cost = distance + penalty
        if self.config.mode == MODE_LEAST_TRANSFER:
            return (transfers, cost)
        if self.config.mode == MODE_COMPREHENSIVE:
            return (cost + TRANSFER_PENALTY_M * transfers, transfers)
        return (cost, transfers)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        start = _SearchState(self.source, None, None, None, 0.0, 0, 0.0, self._key(0.0, 0, 0.0))
        best_by_state = {(self.source, None): start}
        settled = set()
        pq = MinPQ()
        pq.insert(start.key, start)

        while not pq.is_empty():
            state = pq.del_min()
            state_id = (state.station, state.line)
            # Skip stale queue entries.
            if state_id in settled or best_by_state.get(state_id) is not state:
                continue
            settled.add(state_id)

            current = self._best.get(state.station)
            if current is None or state.key < current.key:
                self._best[state.station] = state

            for edge in self.graph.adjacent(state.station):
                neighbor = edge.other(state.station)
                transfers = state.transfers
                if state.line is not None and edge.line != state.line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                distance = state.distance + edge.weight
                penalty = state.penalty
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_M
                key = self._key(distance, transfers, penalty)
                neighbor_id = (neighbor, edge.line)
                if neighbor_id in settled:
                    continue
                old = best_by_state.get(neighbor_id)
                if old is None or key < old.key:
                    new_state = _SearchState(neighbor, edge.line, state, edge, distance,
                                             transfers, penalty, key)
                    best_by_state[neighbor_id] = new_state
                    pq.insert(key, new_state)

        self.dist_to = {station: s.distance for station, s in self._best.items()}

    def is_reachable(self, target: str) -> bool:
        """Return True if a path from the source to `target` exists."""
        return target in self._best

    def path_with_edges(self, target: str):
        """Return the station sequence and edge sequence from source to target.

        Returns:
            (stations, edges): stations is a list of station numbers from source to
            target; edges is the list of Edge objects traversed (len(stations)-1).
            If the target is unreachable, returns ([], []).
        """
        state = self._best.get(target)
        if state is None:
            return [], []
        stations = []
        edges = []
        current = state
        while current is not None:
            stations.append(current.station)
            if current.edge is not None:
                edges.append(current.edge)
            current = current.parent
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: str) -> int:
        """Return the number of line changes on the best path to `target` (0 if unreachable)."""
        state = self._best.get(target)
        return state.transfers if state is not None else 0
