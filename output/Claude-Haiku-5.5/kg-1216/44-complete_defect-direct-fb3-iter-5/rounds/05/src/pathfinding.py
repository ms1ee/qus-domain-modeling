"""Shortest path computation with Dijkstra's algorithm.

The search runs over states ``(station number, current line)``. Changing
lines at a station counts as one transfer, which makes it possible to
enforce a maximum transfer limit, to prefer certain lines, and to optimise
by distance, by transfers, or by a comprehensive cost.

Modes:
    shortest_distance: minimise total travel distance (meters).
    least_transfer:    minimise transfers, then distance.
    comprehensive:     minimise distance plus a penalty per transfer.
"""

from __future__ import annotations

from typing import Optional

from min_pq import MinPQ
from models import Edge, Graph

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES = (MODE_SHORTEST_DISTANCE, MODE_LEAST_TRANSFER, MODE_COMPREHENSIVE)

# Cost (in meter-equivalents) added per transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1000.0
# Cost (in meter-equivalents) added for riding a non-preferred line.
PREFERENCE_PENALTY_M = 500.0


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``VALID_MODES``.
        max_transfers: Maximum number of transfers, or None for no limit.
        preferred_lines: Lines to prefer; riding other lines is penalised.
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unknown mode '{mode}', expected one of {', '.join(VALID_MODES)}")
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = [
            str(line).strip() for line in (preferred_lines or []) if str(line).strip()
        ]


class ShortestPath:
    """Dijkstra-based shortest path search from a source station.

    Attributes:
        dist_to: Actual travel distance (meters) of the best path to each
            reached station.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        if not graph.contains_vertex(source):
            raise ValueError(f"Source station {source} is not in the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {}
        self.transfers_to: dict[int, int] = {}
        self._best_state: dict[int, tuple[int, Optional[str]]] = {}
        self._labels: dict[tuple[int, Optional[str]], dict] = {}
        self._run()

    def _key(self, distance: float, transfers: int, penalty: float) -> tuple:
        """Build the priority key for a label according to the search mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return (transfers, distance + penalty)
        if mode == MODE_COMPREHENSIVE:
            return (distance + penalty + TRANSFER_PENALTY_M * transfers,)
        return (distance + penalty,)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over (station, line) states."""
        prefs = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_state: tuple[int, Optional[str]] = (self.source, None)
        start_label = {
            "key": self._key(0, 0, 0.0),
            "distance": 0,
            "transfers": 0,
            "penalty": 0.0,
            "prev": None,
            "edge": None,
        }
        labels: dict[tuple[int, Optional[str]], dict] = {start_state: start_label}
        pq = MinPQ()
        pq.push(start_label["key"], start_state)
        settled: set[tuple[int, Optional[str]]] = set()

        while not pq.is_empty():
            _, state = pq.pop()
            if state in settled:
                continue
            settled.add(state)
            vertex, cur_line = state
            label = labels[state]

            # The first settled state of a station is its optimal state.
            if vertex not in self._best_state:
                self._best_state[vertex] = state
                self.dist_to[vertex] = label["distance"]
                self.transfers_to[vertex] = label["transfers"]

            for edge in self.graph.adj(vertex):
                nxt = edge.other(vertex)
                line = edge.line
                transfers = label["transfers"]
                if cur_line is not None and line != cur_line:
                    transfers += 1
                if max_transfers is not None and transfers > max_transfers:
                    continue
                nstate = (nxt, line)
                if nstate in settled:
                    continue
                distance = label["distance"] + edge.weight
                penalty = label["penalty"]
                if prefs and line not in prefs:
                    penalty += PREFERENCE_PENALTY_M
                key = self._key(distance, transfers, penalty)
                old = labels.get(nstate)
                if old is None or key < old["key"]:
                    labels[nstate] = {
                        "key": key,
                        "distance": distance,
                        "transfers": transfers,
                        "penalty": penalty,
                        "prev": state,
                        "edge": edge,
                    }
                    pq.push(key, nstate)

        self._labels = labels

    def has_path(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._best_state

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station sequence and edge sequence from source to target.

        Raises:
            PathNotFoundError: If the target cannot be reached.
        """
        if target not in self._best_state:
            raise PathNotFoundError(f"No path to station {target}")
        state = self._best_state[target]
        vertices: list[int] = []
        edges: list[Edge] = []
        while True:
            vertices.append(state[0])
            label = self._labels[state]
            if label["prev"] is None:
                break
            edges.append(label["edge"])
            state = label["prev"]
        vertices.reverse()
        edges.reverse()
        return vertices, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the best path to ``target``.

        Raises:
            PathNotFoundError: If the target cannot be reached.
        """
        if target not in self.transfers_to:
            raise PathNotFoundError(f"No path to station {target}")
        return self.transfers_to[target]
