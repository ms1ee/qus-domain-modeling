"""Dijkstra-based shortest path computation over the subway graph.

The search runs over states (station number, arrival line). This lets the
algorithm count line changes (transfers) exactly, which is required for the
least-transfer and comprehensive modes and for the transfer limit.
Costs are tuples compared lexicographically; every step adds a non-negative
tuple, so Dijkstra's algorithm remains correct.
"""

from __future__ import annotations

from typing import Optional

from min_pq import MinPQ
from models import Edge, Graph, normalize_line_name

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Extra cost (in meters-equivalent) charged for each transfer in comprehensive mode.
TRANSFER_PENALTY_M = 500
# Extra cost charged for each edge that is not on a preferred line.
PREFERENCE_PENALTY_M = 50

State = tuple[int, Optional[str]]


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of VALID_MODES.
        max_transfers: Maximum allowed number of transfers, or None for no limit.
        preferred_lines: Lines that are preferred; edges on other lines are penalized.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode '{mode}', expected one of {VALID_MODES}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise ValueError("max_transfers must be a non-negative integer or None")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines) if preferred_lines else []

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class ShortestPath:
    """Single-source shortest path search using Dijkstra's algorithm.

    Attributes:
        dist_to: Mapping of station number to the actual travelled distance (meters)
            of the best path found to that station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"source station {source} is not in the graph")
        self._graph = graph
        self._source = source
        self._config = config if config is not None else PathfindingConfig()
        self._preferred = {normalize_line_name(line) for line in self._config.preferred_lines}

        self._cost: dict[State, tuple] = {}
        self._dist: dict[State, int] = {}
        self._transfers: dict[State, int] = {}
        self._parent: dict[State, Optional[tuple[State, Edge]]] = {}
        self._node_state: dict[int, State] = {}
        self.dist_to: dict[int, int] = {}

        self._run()

    def _is_non_preferred(self, line: str) -> bool:
        if not self._preferred:
            return False
        return normalize_line_name(line) not in self._preferred

    def _step_cost(self, edge: Edge, transfer: bool) -> tuple:
        """Return the cost increment of traversing ``edge`` for the configured mode."""
        penalty = PREFERENCE_PENALTY_M if self._is_non_preferred(edge.line) else 0
        distance_cost = edge.distance + penalty
        mode = self._config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (1 if transfer else 0, distance_cost)
        if mode == MODE_COMPREHENSIVE:
            return (distance_cost + (TRANSFER_PENALTY_M if transfer else 0),)
        return (distance_cost,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        mode = self._config.mode
        zero: tuple = (0, 0) if mode == MODE_LEAST_TRANSFER else (0,)
        max_transfers = self._config.max_transfers

        start: State = (self._source, None)
        self._cost[start] = zero
        self._dist[start] = 0
        self._transfers[start] = 0
        self._parent[start] = None

        pq: MinPQ[tuple, State] = MinPQ()
        pq.insert(zero, start)
        settled: set[State] = set()

        while not pq.is_empty():
            cost, state = pq.del_min()
            if state in settled or cost != self._cost[state]:
                continue  # stale queue entry
            settled.add(state)

            node, line = state
            for edge in self._graph.adj(node):
                nxt = edge.other(node)
                transfer = line is not None and edge.line != line
                new_transfers = self._transfers[state] + (1 if transfer else 0)
                if max_transfers is not None and new_transfers > max_transfers:
                    continue

                next_state: State = (nxt, edge.line)
                if next_state in settled:
                    continue

                step = self._step_cost(edge, transfer)
                new_cost = tuple(a + b for a, b in zip(cost, step))
                old_cost = self._cost.get(next_state)
                if old_cost is None or new_cost < old_cost:
                    self._cost[next_state] = new_cost
                    self._dist[next_state] = self._dist[state] + edge.distance
                    self._transfers[next_state] = new_transfers
                    self._parent[next_state] = (state, edge)
                    pq.insert(new_cost, next_state)

        self._select_node_states()

    def _select_node_states(self) -> None:
        """Choose the best reached state for every station."""
        best: dict[int, State] = {}
        for state, cost in self._cost.items():
            node = state[0]
            current = best.get(node)
            if current is None or (cost, self._dist[state]) < (self._cost[current], self._dist[current]):
                best[node] = state
        self._node_state = best
        self.dist_to = {node: self._dist[state] for node, state in best.items()}

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable from the source under the constraints."""
        return target in self._node_state

    def distance_to(self, target: int) -> int:
        """Return the travelled distance in meters to ``target``.

        Raises:
            ValueError: If the target is unreachable.
        """
        if target not in self._node_state:
            raise ValueError(f"station {target} is unreachable")
        return self._dist[self._node_state[target]]

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station sequence and the edges used to reach ``target``.

        Returns:
            (stations, edges) where stations starts at the source and ends at the
            target, and edges[i] connects stations[i] and stations[i + 1].
            Both lists are empty if the target is unreachable.
        """
        state = self._node_state.get(target)
        if state is None:
            return [], []

        nodes: list[int] = []
        edges: list[Edge] = []
        current: Optional[State] = state
        while current is not None:
            nodes.append(current[0])
            parent = self._parent[current]
            if parent is None:
                break
            previous_state, edge = parent
            edges.append(edge)
            current = previous_state

        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target``.

        Returns 0 if the target is unreachable.
        """
        _, edges = self.path_with_edges(target)
        return sum(1 for prev, cur in zip(edges, edges[1:]) if prev.line != cur.line)
