"""Shortest path computation with Dijkstra's algorithm over the subway graph.

The search runs over states ``(station, arriving_line, transfers_so_far)`` so
that transfer counts, maximum transfer limits and line preferences can be
honoured exactly while still reconstructing the full path.

Dominance pruning is applied per (station, arriving line): a state is skipped
when another state at the same station and line is no worse in transfers,
distance and preference penalty. This keeps the search finite even when no
transfer limit is configured, because revisiting interchange stations only
adds transfers and distance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from models import Edge, Graph
from priority_queue import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES: Tuple[str, ...] = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Penalty (in meters-equivalent) for each transfer, used by comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Penalty (in meters-equivalent) for each ride on a line not in the preference list.
PREFERENCE_PENALTY_METERS = 300.0

State = Tuple[int, Optional[str], int]


class PathNotFoundError(Exception):
    """Raised when no path satisfying the constraints exists."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines the passenger prefers; rides on other lines are penalised.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list = list(preferred_lines) if preferred_lines else []


@dataclass
class _Label:
    """Best known information for a search state."""

    key: tuple
    distance: float
    transfers: int
    off_preference: int
    prev: Optional[State]
    edge: Optional[Edge]


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source station.

    Attributes:
        dist_to: Mapping of station number to the physical distance (meters)
            of the best path found to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_station(source):
            raise ValueError(f"Unknown source station number: {source}")
        self.graph = graph
        self.source = source
        self.config = config or PathfindingConfig()
        self.dist_to: Dict[int, float] = {}
        self._labels: Dict[State, _Label] = {}
        self._best_state: Dict[int, State] = {}
        self._run()

    def _make_key(self, distance: float, transfers: int, off_preference: int) -> tuple:
        """Build the priority key of a state according to the query mode."""
        pref_penalty = PREFERENCE_PENALTY_METERS * off_preference
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + pref_penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + TRANSFER_PENALTY_METERS * transfers + pref_penalty, transfers)
        return (distance + pref_penalty, transfers)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm with a priority queue and dominance pruning."""
        start: State = (self.source, None, 0)
        start_key = self._make_key(0.0, 0, 0)
        self._labels[start] = _Label(start_key, 0.0, 0, 0, None, None)

        pq = MinPQ()
        pq.push(start_key, start)
        settled: Set[State] = set()
        # Pareto frontier of expanded states per (station, arriving line):
        # entries are (transfers, distance, off_preference).
        frontier: Dict[Tuple[int, Optional[str]], List[Tuple[int, float, int]]] = {}
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            key, state = pq.pop()
            if state in settled:
                continue
            label = self._labels[state]
            if key != label.key:
                # Stale queue entry; a better label has been recorded since.
                continue

            node, line, transfers = state
            bucket = frontier.setdefault((node, line), [])
            dominated = False
            for t_seen, d_seen, o_seen in bucket:
                if t_seen <= transfers and d_seen <= label.distance and o_seen <= label.off_preference:
                    dominated = True
                    break
            if dominated:
                continue
            bucket.append((transfers, label.distance, label.off_preference))
            settled.add(state)

            for edge in self.graph.adjacent_edges(node):
                nxt = edge.other_end(node)
                new_transfers = transfers + (1 if line is not None and edge.line != line else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue
                new_distance = label.distance + edge.weight
                new_off = label.off_preference + (1 if preferred and edge.line not in preferred else 0)
                new_state: State = (nxt, edge.line, new_transfers)
                if new_state in settled:
                    continue
                new_key = self._make_key(new_distance, new_transfers, new_off)
                existing = self._labels.get(new_state)
                if existing is not None and new_key >= existing.key:
                    continue
                self._labels[new_state] = _Label(new_key, new_distance, new_transfers, new_off, state, edge)
                pq.push(new_key, new_state)

        # Choose the best label for each station across all arriving-line states.
        for state, label in self._labels.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or label.key < self._labels[best].key:
                self._best_state[node] = state
        self.dist_to = {node: self._labels[st].distance for node, st in self._best_state.items()}

    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configured constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[list, list]:
        """Backtrack the optimal path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` is the list of station
            numbers from source to target and ``edges`` the list of traversed Edge
            objects in the same order (``len(edges) == len(stations) - 1``).

        Raises:
            PathNotFoundError: If the target is unreachable under the constraints.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"No path found to station number {target}")
        state = self._best_state[target]
        stations: list = []
        edges: list = []
        while True:
            label = self._labels[state]
            stations.append(state[0])
            if label.prev is None:
                break
            if label.edge is not None:
                edges.append(label.edge)
            state = label.prev
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes along the path to ``target``.

        Raises:
            PathNotFoundError: If the target is unreachable.
        """
        _, edges = self.path_with_edges(target)
        count = 0
        for previous, current in zip(edges, edges[1:]):
            if previous.line != current.line:
                count += 1
        return count
