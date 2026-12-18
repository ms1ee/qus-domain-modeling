"""Shortest path computation based on Dijkstra's algorithm.

The search runs over states (station number, arrival line) so that line
changes can be counted as transfers. The cost function depends on the mode:

* shortest_distance : minimise total distance (meters)
* least_transfer    : minimise transfers first, then distance
* comprehensive     : distance plus a penalty per transfer

Preferred lines (if configured) make edges on other lines look longer,
so the search favours routes that stay on the preferred lines.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from minpq import MinPQ
from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Equivalent distance (meters) added per transfer in comprehensive mode.
TRANSFER_PENALTY_METERS = 1000.0
# Extra relative cost applied to edges that are not on a preferred line.
OFF_PREFERENCE_FACTOR = 0.5

State = Tuple[int, Optional[str]]


class PathfindingConfig:
    """Configuration for a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum allowed transfers, or None for no limit.
        preferred_lines: list of line names to prefer.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[Sequence[str]] = None,
    ) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: List[str] = list(preferred_lines) if preferred_lines else []

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"Unsupported mode {self.mode!r}; expected one of {', '.join(VALID_MODES)}"
            )
        if self.max_transfers is not None:
            if not isinstance(self.max_transfers, int) or isinstance(self.max_transfers, bool):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class ShortestPath:
    """Dijkstra-based shortest path computation from a single source.

    Attributes:
        dist_to: dict mapping reachable station number -> actual distance (meters)
            of the path selected for that station.
        transfers_to: dict mapping reachable station number -> number of transfers.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.config.validate()

        self.dist_to: Dict[int, float] = {}
        self.transfers_to: Dict[int, int] = {}
        # state -> (cost, actual distance, effective distance, transfers)
        self._labels: Dict[State, tuple] = {}
        # state -> (previous state, edge used)
        self._edge_to: Dict[State, tuple] = {}
        # station number -> best state reaching it
        self._best_state: Dict[int, State] = {}
        self._run()

    # ------------------------------------------------------------------
    # Cost model
    # ------------------------------------------------------------------
    def _cost(self, effective_distance: float, transfers: int) -> tuple:
        """Build the comparable cost tuple for the configured mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, effective_distance)
        if mode == MODE_COMPREHENSIVE:
            return (effective_distance + TRANSFER_PENALTY_METERS * transfers,)
        return (effective_distance,)

    def _effective_distance(self, edge: Edge) -> float:
        """Distance used for optimisation, inflated for non-preferred lines."""
        prefs = self.config.preferred_lines
        if prefs and edge.line not in prefs:
            return edge.distance * (1.0 + OFF_PREFERENCE_FACTOR)
        return float(edge.distance)

    # ------------------------------------------------------------------
    # Dijkstra main loop
    # ------------------------------------------------------------------
    def _run(self) -> None:
        start: State = (self.source, None)
        start_cost = self._cost(0.0, 0)
        self._labels[start] = (start_cost, 0, 0.0, 0)

        pq = MinPQ()
        pq.insert(start_cost, start)
        settled = set()
        max_transfers = self.config.max_transfers

        while not pq.is_empty():
            _, state = pq.del_min()
            if state in settled:
                continue
            settled.add(state)

            node, line = state
            _, dist, eff, trans = self._labels[state]

            for edge in self.graph.neighbors(node):
                nxt = edge.other(node)
                new_trans = trans + (1 if (line is not None and edge.line != line) else 0)
                if max_transfers is not None and new_trans > max_transfers:
                    continue
                new_state: State = (nxt, edge.line)
                if new_state in settled:
                    continue
                new_dist = dist + edge.distance
                new_eff = eff + self._effective_distance(edge)
                new_cost = self._cost(new_eff, new_trans)
                old = self._labels.get(new_state)
                if old is None or new_cost < old[0]:
                    self._labels[new_state] = (new_cost, new_dist, new_eff, new_trans)
                    self._edge_to[new_state] = (state, edge)
                    pq.insert(new_cost, new_state)

        # Select the best state for every station.
        for state, label in self._labels.items():
            node = state[0]
            best = self._best_state.get(node)
            if best is None or label[0] < self._labels[best][0]:
                self._best_state[node] = state

        for node, state in self._best_state.items():
            _, dist, _, trans = self._labels[state]
            self.dist_to[node] = dist
            self.transfers_to[node] = trans

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the current configuration."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> Tuple[List[int], List[Edge]]:
        """Return (station numbers, edges) of the path from source to target.

        Raises:
            ValueError: if target is unreachable.
        """
        if not self.has_path_to(target):
            raise ValueError(f"Station number {target} is unreachable from the source")
        state = self._best_state[target]
        nodes: List[int] = []
        edges: List[Edge] = []
        while True:
            nodes.append(state[0])
            if state not in self._edge_to:
                break
            prev_state, edge = self._edge_to[state]
            edges.append(edge)
            state = prev_state
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line transfers on the path to ``target``."""
        if target not in self.transfers_to:
            raise ValueError(f"Station number {target} is unreachable from the source")
        return self.transfers_to[target]

    def get_distance(self, target: int) -> float:
        """Return the actual path distance (meters) to ``target``."""
        if target not in self.dist_to:
            raise ValueError(f"Station number {target} is unreachable from the source")
        return self.dist_to[target]
