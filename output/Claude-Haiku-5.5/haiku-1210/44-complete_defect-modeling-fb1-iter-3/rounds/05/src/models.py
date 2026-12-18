"""Core graph data structures for the subway network.

The network is modeled as a weighted undirected graph. Station numbers (integers)
are the vertices, and the weight of every edge is the inter-station distance in
meters. Station names and line affiliations are kept in ``Graph.station_lines``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class Edge:
    """A directed view of an undirected weighted edge between two stations.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Distance between the stations in meters.
        line: Name of the subway line operating the connection.
    """

    source: int
    dest: int
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers are assigned by the caller; the graph only stores them as
    vertices. Each undirected edge is stored once in each endpoint's adjacency
    list, so ``adjacent(v)`` returns the edges that leave ``v``.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edge_count: int = 0
        # Mapping from station name to the list of lines serving the station.
        self.station_lines: Dict[str, List[str]] = {}
        self.data_source: str = ""

    # ------------------------------------------------------------------ vertices
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex (station number) if it does not already exist."""
        self._adjacency.setdefault(vertex, [])

    def add_node(self, vertex: int) -> None:
        """Alias of ``add_vertex``."""
        self.add_vertex(vertex)

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def has_node(self, vertex: int) -> bool:
        """Alias of ``has_vertex``."""
        return self.has_vertex(vertex)

    def vertices(self) -> List[int]:
        """Return all vertex numbers in insertion order."""
        return list(self._adjacency)

    def nodes(self) -> List[int]:
        """Alias of ``vertices``."""
        return self.vertices()

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    # ---------------------------------------------------------------------- edges
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between two stations.

        Args:
            edge: The edge to add. Its endpoints are created if missing.

        Raises:
            ValueError: If the distance is negative.
        """
        if edge.distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        self._edge_count += 1

    def adjacent(self, vertex: int) -> List[Edge]:
        """Return the edges leaving the given vertex (empty list if unknown)."""
        return self._adjacency.get(vertex, [])

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    # ------------------------------------------------------------ station lines
    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the lines serving a station, removing duplicates while keeping order."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def lines_of(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving the station."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1
