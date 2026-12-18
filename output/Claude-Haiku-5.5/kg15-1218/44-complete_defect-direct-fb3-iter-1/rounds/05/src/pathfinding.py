"""Path calculation module.

Implements a heap-based priority queue (``MinPQ``) and a Dijkstra-based
shortest path search (``ShortestPath``) over the subway graph.

Search states are ``(station_number, line_of_arrival, transfers_so_far)``.
This makes transfer counting exact, so that transfer limits and the
least-transfer / comprehensive modes can be honoured correctly, including at
multi-line interchange stations.
"""

import heapq
import itertools
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost added per transfer in comprehensive mode, expressed in meters.
TRANSFER_PENALTY_M = 1000.0
# Cost added per transfer in least_transfer mode (dominates distance).
TRANSFER_WEIGHT_LEAST = 1e9
# Soft cost added for each edge not on a preferred line (meters).
PREFERENCE_PENALTY_M = 300.0
# Internal safety cap on transfers when no maximum is configured.
HARD_TRANSFER_LIMIT = 10

State = Tuple[int, str, int]


class NoPathError(Exception):
    """Raised when no path exists between two stations under the constraints."""


@dataclass
class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum number of allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger (soft preference).
    """

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)

    def __post_init__(self):
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{self.mode}', expected one of {VALID_MODES}")
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or self.max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        if self.preferred_lines is None:
            self.preferred_lines = []


class MinPQ:
    """Min priority queue backed by a binary heap (``heapq``).

    Items with equal keys are dequeued in insertion order.
    """

    def __init__(self):
        self._heap: List[Tuple[float, int, object]] = []
        self._counter = itertools.count()

    def insert(self, key: float, item: object) -> None:
        heapq.heappush(self._heap, (key, next(self._counter), item))

    def delete_min(self) -> Tuple[float, object]:
        if not self._heap:
            raise IndexError("delete_min from an empty priority queue")
        key, _, item = heapq.heappop(self._heap)
        return key, item

    def min_key(self) -> float:
        if not self._heap:
            raise IndexError("min_key from an empty priority queue")
        return self._heap[0][0]

    def is_empty(self) -> bool:
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)


class ShortestPath:
    """Dijkstra-based optimal path search from a single source station.

    Attributes:
        dist_to: Mapping of station number to the physical distance (meters)
            of the best path found to that station.
        transfers_to: Mapping of station number to the number of transfers
            on the best path found to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None):
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()
        self._start: State = (source, "", 0)

        self._score: Dict[State, float] = {}
        self._dist: Dict[State, float] = {}
        self._trans: Dict[State, int] = {}
        self._edge_to: Dict[State, Tuple[State, Edge]] = {}
        self._best: Dict[int, State] = {}

        self.dist_to: Dict[int, float] = {}
        self.transfers_to: Dict[int, int] = {}

        self._run()

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line, transfers) states."""
        mode = self._config.mode
        max_transfers = self._config.max_transfers
        cap = HARD_TRANSFER_LIMIT if max_transfers is None else max_transfers
        preferred = set(self._config.preferred_lines or [])

        self._score[self._start] = 0.0
        self._dist[self._start] = 0.0
        self._trans[self._start] = 0

        pq = MinPQ()
        pq.insert(0.0, self._start)

        while not pq.is_empty():
            score, state = pq.delete_min()
            if score > self._score[state]:
                continue  # stale queue entry
            vertex, cur_line, transfers = state
            distance = self._dist[state]

            for edge in self._graph.neighbors(vertex):
                nxt = edge.other_end(vertex)
                if nxt == vertex:
                    continue

                transfer = cur_line != "" and cur_line != edge.line
                new_transfers = transfers + (1 if transfer else 0)
                if new_transfers > cap:
                    continue

                increment = float(edge.weight)
                if mode == MODE_LEAST_TRANSFER and transfer:
                    increment += TRANSFER_WEIGHT_LEAST
                elif mode == MODE_COMPREHENSIVE and transfer:
                    increment += TRANSFER_PENALTY_M
                if preferred and mode != MODE_SHORTEST_DISTANCE and edge.line not in preferred:
                    increment += PREFERENCE_PENALTY_M

                new_state: State = (nxt, edge.line, new_transfers)
                new_score = score + increment
                old = self._score.get(new_state)
                if old is None or new_score < old:
                    self._score[new_state] = new_score
                    self._dist[new_state] = distance + edge.weight
                    self._trans[new_state] = new_transfers
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_score, new_state)

        self._select_best_states()

    def _select_best_states(self) -> None:
        """Pick the best reached state for every station."""
        for state, score in self._score.items():
            vertex = state[0]
            current = self._best.get(vertex)
            if (
                current is None
                or score < self._score[current]
                or (score == self._score[current] and self._dist[state] < self._dist[current])
            ):
                self._best[vertex] = state
        for vertex, state in self._best.items():
            self.dist_to[vertex] = self._dist[state]
            self.transfers_to[vertex] = self._trans[state]

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the ordered list of
            station numbers from source to target and ``edges`` the ordered list of
            edges traversed (``len(edges) == len(stations) - 1``).

        Raises:
            NoPathError: If the target is unreachable.
        """
        state = self._best.get(target)
        if state is None:
            raise NoPathError(f"No path to station number {target}")

        stations = [target]
        edges: List[Edge] = []
        while state != self._start:
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            stations.append(prev_state[0])
            state = prev_state

        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line transfers on the best path to ``target``."""
        if target not in self.transfers_to:
            raise NoPathError(f"No path to station number {target}")
        return self.transfers_to[target]
