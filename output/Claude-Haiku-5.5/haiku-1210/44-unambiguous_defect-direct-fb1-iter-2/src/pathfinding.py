"""Path computation on the subway graph using Dijkstra's algorithm.

The search runs over states ``(station_number, arrival_line)`` so that line
changes (transfers) can be counted and constrained. Three query modes are
supported:

* ``shortest_distance``: minimise the total distance in meters.
* ``least_transfer``:    minimise the number of transfers, then the distance.
* ``comprehensive``:     minimise distance plus a penalty per transfer.

``PathfindingConfig.max_transfers`` prunes routes that exceed the transfer
limit, and ``PathfindingConfig.preferred_lines`` adds a penalty to segments
that run on lines outside the preferred list (a soft preference).
"""

from typing import Dict, List, Optional, Tuple

from min_pq import MinPQ
from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

TRANSFER_PENALTY_M = 500.0       # extra cost of one transfer in comprehensive mode
PREFERENCE_PENALTY_M = 500.0     # extra cost of a segment outside preferred lines
LEAST_TRANSFER_WEIGHT = 1e9      # makes one transfer outweigh any distance

State = Tuple[int, Optional[str]]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum allowed transfers, or None for no limit.
        preferred_lines: Lines preferred by the passenger (may be empty).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[List[str]] = None,
    ) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{self.mode}', expected one of {', '.join(VALID_MODES)}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")


class ShortestPath:
    """Single-source shortest path computation.

    Args:
        graph: The subway graph.
        source: Station number of the starting station.
        config: Query configuration; defaults to ``PathfindingConfig()``.

    Attributes:
        dist_to: Actual distance in meters from the source to each reachable
            station along the best route found for that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")

        self.dist_to: Dict[int, float] = {}
        self._start: State = (source, None)
        self._score: Dict[State, float] = {}
        self._distance: Dict[State, float] = {}
        self._transfers: Dict[State, int] = {}
        self._penalty: Dict[State, float] = {}
        self._parent: Dict[State, Tuple[State, Edge]] = {}
        self._best: Dict[int, State] = {}
        self._run()

    # ----- cost model -----------------------------------------------------
    def _score_of(self, distance: float, transfers: int, penalty: float) -> float:
        """Return the priority of a state according to the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return transfers * LEAST_TRANSFER_WEIGHT + distance + penalty
        if mode == MODE_COMPREHENSIVE:
            return distance + transfers * TRANSFER_PENALTY_M + penalty
        return distance + penalty

    # ----- Dijkstra -------------------------------------------------------
    def _run(self) -> None:
        """Run Dijkstra's algorithm over (station, line) states."""
        start = self._start
        self._score[start] = 0.0
        self._distance[start] = 0
        self._transfers[start] = 0
        self._penalty[start] = 0.0

        pq = MinPQ()
        pq.insert(0.0, start)
        settled = set()
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)
            node, line = state

            for edge in self.graph.adjacent(node):
                nxt = edge.other(node)
                is_transfer = line is not None and edge.line != line
                transfers = self._transfers[state] + (1 if is_transfer else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                next_state: State = (nxt, edge.line)
                if next_state in settled:
                    continue

                distance = self._distance[state] + edge.weight
                penalty = self._penalty[state]
                if preferred and edge.line not in preferred:
                    penalty += PREFERENCE_PENALTY_M
                score = self._score_of(distance, transfers, penalty)

                if next_state not in self._score or score < self._score[next_state]:
                    self._score[next_state] = score
                    self._distance[next_state] = distance
                    self._transfers[next_state] = transfers
                    self._penalty[next_state] = penalty
                    self._parent[next_state] = (state, edge)
                    pq.insert(score, next_state)

        # Pick the best state for every station and expose distances.
        for state, score in self._score.items():
            node = state[0]
            if node not in self._best or score < self._score[self._best[node]]:
                self._best[node] = state
        self._best[self.source] = start
        for node, state in self._best.items():
            self.dist_to[node] = self._distance[state]

    # ----- queries --------------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the configuration."""
        return target in self._best

    def get_distance(self, target: int) -> float:
        """Return the distance in meters to ``target`` (raises KeyError if unreachable)."""
        return self.dist_to[target]

    def get_transfer_count(self, target: int) -> int:
        """Return the number of transfers on the best route to ``target`` (0 if unreachable)."""
        if target not in self._best:
            return 0
        return self._transfers[self._best[target]]

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return the station numbers and edges of the best route to ``target``.

        Returns:
            ``(stations, edges)`` where ``stations`` starts with the source and
            ends with ``target``, and ``edges[i]`` joins ``stations[i]`` and
            ``stations[i + 1]``. Unreachable targets yield ``([], [])``.
        """
        if target not in self._best:
            return [], []
        state = self._best[target]
        nodes = [state[0]]
        edges: List[Edge] = []
        while state != self._start:
            previous, edge = self._parent[state]
            edges.append(edge)
            nodes.append(previous[0])
            state = previous
        nodes.reverse()
        edges.reverse()
        return nodes, edges
