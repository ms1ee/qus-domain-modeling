"""Shortest path computation on the subway graph using Dijkstra's algorithm.

Three query modes are supported:

* ``shortest_distance``: minimise total distance in meters.
* ``least_transfer``: minimise the number of line changes, then distance.
* ``comprehensive``: minimise a generalised cost made of distance, a
  penalty per transfer and a penalty for edges outside the preferred lines.

Because the transfer cost depends on the line used to arrive at a station,
each station keeps the label (cost, distance, transfers, last line) of the
best path found so far.
"""

from __future__ import annotations

from typing import Optional

from minpq import MinPQ
from models import Edge, Graph

# Equivalent distance (meters) added for every transfer in comprehensive mode.
TRANSFER_PENALTY_M = 1500
# Equivalent distance (meters) added for each edge outside the preferred lines
# in comprehensive mode.
PREFERENCE_PENALTY_M = 800


class PathNotFoundError(Exception):
    """Raised when no path exists between two stations under the given constraints."""


class PathfindingConfig:
    """Configuration of a path query.

    Attributes:
        mode: One of ``MODES``.
        max_transfers: Maximum number of transfers allowed, or None for no limit.
        preferred_lines: Lines preferred in comprehensive mode.
    """

    MODES = ("shortest_distance", "least_transfer", "comprehensive")

    def __init__(
        self,
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        preferred_lines: Optional[list[str]] = None,
    ) -> None:
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines: list[str] = list(preferred_lines or [])
        self.validate()

    def validate(self) -> None:
        """Raise ValueError if the configuration is invalid."""
        if self.mode not in self.MODES:
            raise ValueError(f"Unknown mode '{self.mode}', expected one of {self.MODES}")
        if self.max_transfers is not None:
            if isinstance(self.max_transfers, bool) or not isinstance(self.max_transfers, int):
                raise ValueError("max_transfers must be an integer")
            if self.max_transfers < 0:
                raise ValueError("max_transfers must be non-negative")
        if not all(isinstance(line, str) for line in self.preferred_lines):
            raise ValueError("preferred_lines must be a list of strings")


class ShortestPath:
    """Single-source shortest paths computed with Dijkstra's algorithm.

    Args:
        graph: The subway graph.
        source: Station number of the starting station.
        config: Query configuration; defaults to shortest-distance mode.
    """

    def __init__(self, graph: Graph, source: int, config: Optional[PathfindingConfig] = None) -> None:
        self.config = config or PathfindingConfig()
        self.config.validate()
        if not graph.has_vertex(source):
            raise ValueError(f"Source station number {source} is not in the graph")
        self._graph = graph
        self._source = source
        # station number -> (generalised cost, distance m, transfers, last line)
        self._labels: dict[int, tuple[int, int, int, Optional[str]]] = {}
        self._edge_to: dict[int, Edge] = {}
        self._settled: set[int] = set()
        self.dist_to: dict[int, int] = {}
        self._run()

    @property
    def source(self) -> int:
        """Station number of the starting station."""
        return self._source

    def _key(self, label: tuple[int, int, int, Optional[str]]) -> tuple[int, int]:
        """Priority key of a label according to the configured mode."""
        gen, dist, transfers, _ = label
        mode = self.config.mode
        if mode == "least_transfer":
            return (transfers, dist)
        if mode == "comprehensive":
            return (gen, dist)
        return (dist, transfers)

    def _run(self) -> None:
        """Execute Dijkstra's algorithm with an indexed priority queue."""
        graph = self._graph
        mode = self.config.mode
        max_transfers = self.config.max_transfers
        preferred = set(self.config.preferred_lines)

        pq = MinPQ(graph.max_vertex() + 1)
        start_label = (0, 0, 0, None)
        self._labels[self._source] = start_label
        pq.insert(self._source, self._key(start_label))

        while not pq.is_empty():
            u = pq.del_min()
            self._settled.add(u)
            gen_u, dist_u, tr_u, line_u = self._labels[u]

            for edge in graph.adjacent(u):
                v = edge.other(u)
                if v in self._settled:
                    continue

                changes_line = line_u is not None and edge.line != line_u
                tr_v = tr_u + (1 if changes_line else 0)
                if max_transfers is not None and tr_v > max_transfers:
                    continue

                dist_v = dist_u + edge.weight
                gen_v = gen_u + edge.weight
                if changes_line:
                    gen_v += TRANSFER_PENALTY_M
                if mode == "comprehensive" and preferred and edge.line not in preferred:
                    gen_v += PREFERENCE_PENALTY_M

                candidate = (gen_v, dist_v, tr_v, edge.line)
                candidate_key = self._key(candidate)
                if v in self._labels and candidate_key >= self._key(self._labels[v]):
                    continue

                self._labels[v] = candidate
                self._edge_to[v] = edge
                if pq.contains(v):
                    pq.decrease_key(v, candidate_key)
                else:
                    pq.insert(v, candidate_key)

        self.dist_to = {vertex: label[1] for vertex, label in self._labels.items()}

    def has_path_to(self, target: int) -> bool:
        """Return True if ``target`` is reachable under the query constraints."""
        return target in self._labels

    def path_with_edges(self, target: int) -> tuple[list[int], list[Edge]]:
        """Reconstruct the path from the source to ``target``.

        Returns:
            A tuple ``(stations, edges)`` where ``stations`` lists station numbers
            from source to target and ``edges`` lists the traversed edges in the
            same order. Both are empty if the target is unreachable.
        """
        if target not in self._labels:
            return [], []
        stations = [target]
        edges: list[Edge] = []
        vertex = target
        while vertex != self._source:
            edge = self._edge_to[vertex]
            edges.append(edge)
            vertex = edge.other(vertex)
            stations.append(vertex)
        stations.reverse()
        edges.reverse()
        return stations, edges

    def get_transfer_count(self, target: int) -> int:
        """Return the number of line changes on the path to ``target`` (0 if unreachable)."""
        label = self._labels.get(target)
        return label[2] if label is not None else 0
