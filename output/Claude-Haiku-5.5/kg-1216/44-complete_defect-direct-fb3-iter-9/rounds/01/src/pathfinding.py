"""Shortest-path search over the subway graph using Dijkstra's algorithm.

The search runs over labels of the form (station, arrival line, transfers),
which allows the algorithm to count line transfers exactly and to honour the
maximum-transfer limit. Cost functions per mode:

  shortest_distance : distance (+ line-preference penalty)
  least_transfer    : transfers * LEAST_TRANSFER_WEIGHT + distance (+ penalty)
  comprehensive     : distance + transfers * TRANSFER_PENALTY_M (+ penalty)

All cost increments are non-negative, so Dijkstra's algorithm is correct.
"""

from __future__ import annotations

from models import Edge, Graph
from priority_queue import MinPQ

MODE_SHORTEST_DISTANCE = "shortest_distance"
MODE_LEAST_TRANSFER = "least_transfer"
MODE_COMPREHENSIVE = "comprehensive"
VALID_MODES: tuple[str, ...] = (
    MODE_SHORTEST_DISTANCE,
    MODE_LEAST_TRANSFER,
    MODE_COMPREHENSIVE,
)

TRANSFER_PENALTY_M = 1000.0           # equivalent distance cost of one transfer (comprehensive)
LEAST_TRANSFER_WEIGHT = 1.0e9         # dominant weight per transfer (least_transfer)
NON_PREFERRED_LINE_PENALTY_M = 300.0  # cost per segment on a non-preferred line


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: one of VALID_MODES.
        max_transfers: maximum number of allowed transfers, or None for no limit.
        preferred_lines: list of preferred line names (empty = no preference).
    """

    def __init__(
        self,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: int | None = None,
        preferred_lines: list[str] | None = None,
    ) -> None:
        if mode not in VALID_MODES:
            raise ValueError(
                f"unknown mode '{mode}'; expected one of {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines or [])

    def __repr__(self) -> str:
        return (
            f"PathfindingConfig(mode={self.mode!r}, max_transfers={self.max_transfers!r}, "
            f"preferred_lines={self.preferred_lines!r})"
        )


class _Record:
    """Best known label for a (station, line, transfers) state."""

    __slots__ = ("station", "line", "distance", "transfers", "penalty", "cost", "prev", "edge")

    def __init__(
        self,
        station: int,
        line: str | None,
        distance: float,
        transfers: int,
        penalty: float,
        cost: float,
        prev: tuple | None,
        edge: Edge | None,
    ) -> None:
        self.station = station
        self.line = line
        self.distance = distance
        self.transfers = transfers
        self.penalty = penalty
        self.cost = cost
        self.prev = prev
        self.edge = edge


class ShortestPath:
    """Dijkstra-based optimal path computation from a single source station.

    Attributes:
        dist_to: dict mapping every station number -> optimal cost (equals the
            total distance in shortest_distance mode). Unreachable stations
            map to float('inf').
    """

    def __init__(self, graph: Graph, source: int, config: PathfindingConfig | None = None) -> None:
        if not graph.has_vertex(source):
            raise ValueError(f"source {source} is not a vertex of the graph")
        self.graph = graph
        self.source = source
        self.config = config if config is not None else PathfindingConfig()
        self.dist_to: dict[int, float] = {v: float("inf") for v in graph.vertices()}
        self._records: dict[tuple, _Record] = {}
        self._best_key: dict[int, tuple] = {}
        self._run()

    def _cost(self, distance: float, transfers: int, penalty: float) -> float:
        """Compute the scalar cost of a label according to the query mode."""
        mode = self.config.mode
        if mode == MODE_LEAST_TRANSFER:
            return transfers * LEAST_TRANSFER_WEIGHT + distance + penalty
        if mode == MODE_COMPREHENSIVE:
            return distance + transfers * TRANSFER_PENALTY_M + penalty
        return distance + penalty

    def _run(self) -> None:
        """Execute Dijkstra's algorithm over the label graph."""
        preferred = set(self.config.preferred_lines)
        max_transfers = self.config.max_transfers

        start_key = (self.source, None, 0)
        self._records[start_key] = _Record(self.source, None, 0.0, 0, 0.0, 0.0, None, None)

        pq = MinPQ()
        pq.insert(0.0, start_key)
        settled: set[tuple] = set()

        while not pq.is_empty():
            _, key = pq.del_min()
            if key in settled:
                continue
            settled.add(key)
            rec = self._records[key]

            for edge in self.graph.adjacent(rec.station):
                nxt = edge.other_end(rec.station)
                switches = rec.line is not None and edge.line != rec.line
                transfers = rec.transfers + (1 if switches else 0)
                if max_transfers is not None and transfers > max_transfers:
                    continue

                distance = rec.distance + edge.weight
                penalty = rec.penalty
                if preferred and edge.line not in preferred:
                    penalty += NON_PREFERRED_LINE_PENALTY_M

                cost = self._cost(distance, transfers, penalty)
                next_key = (nxt, edge.line, transfers)
                current = self._records.get(next_key)
                if current is not None and current.cost <= cost:
                    continue

                self._records[next_key] = _Record(
                    nxt, edge.line, distance, transfers, penalty, cost, key, edge
                )
                pq.insert(cost, next_key)

        # Select the best label per station and expose dist_to.
        for key, rec in self._records.items():
            best = self._best_key.get(rec.station)
            if best is None or rec.cost < self._records[best].cost:
                self._best_key[rec.station] = key
                self.dist_to[rec.station] = rec.cost

    # ----- public query API --------------------------------------------------
    def has_path_to(self, target: int) -> bool:
        """Return True if `target` is reachable under the query constraints."""
        return target in self._best_key

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Return the station sequence and edge sequence from source to target.

        Returns ([], []) if the target is unreachable.
        """
        if target not in self._best_key:
            return [], []
        nodes: list[int] = []
        edges: list[Edge] = []
        key: tuple | None = self._best_key[target]
        while key is not None:
            rec = self._records[key]
            nodes.append(rec.station)
            if rec.edge is not None:
                edges.append(rec.edge)
            key = rec.prev
        nodes.reverse()
        edges.reverse()
        return nodes, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line transfers on the optimal path (0 if unreachable)."""
        if target not in self._best_key:
            return 0
        return self._records[self._best_key[target]].transfers

    def get_total_distance(self, target: int) -> float:
        """Return the real travelled distance in meters (inf if unreachable)."""
        if target not in self._best_key:
            return float("inf")
        return self._records[self._best_key[target]].distance
