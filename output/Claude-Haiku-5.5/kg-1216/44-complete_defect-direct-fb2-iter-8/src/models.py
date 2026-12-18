"""Graph data model for the subway network.

Station numbers (vertices) are integers assigned by the caller (see
``network.SubwayNetwork``). The graph is an undirected weighted graph whose
edge weight is the physical distance in meters.
"""
from __future__ import annotations

from typing import Iterable


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line the segment belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of edge {self!r}")

    def __repr__(self) -> str:
        return (
            f"Edge(source={self.source}, dest={self.dest}, "
            f"distance={self.distance}, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of lines serving it.
    """

    def __init__(self) -> None:
        self._adj: dict[int, list[Edge]] = {}
        self._edges: list[Edge] = []
        self.station_lines: dict[str, list[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> list[int]:
        """Return all vertex numbers."""
        return list(self._adj.keys())

    def vertex_count(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating missing endpoint vertices.

        Raises:
            ValueError: For self-loops or negative distances.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        if edge.distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex: int) -> list[Edge]:
        """Return the incident edges of a vertex (empty list if unknown)."""
        return self._adj.get(vertex, [])

    def edges(self) -> list[Edge]:
        """Return all edges once each."""
        return list(self._edges)

    def edge_count(self) -> int:
        """Return the number of edges."""
        return len(self._edges)

    def __contains__(self, vertex: object) -> bool:
        return vertex in self._adj

    def __repr__(self) -> str:
        return f"Graph(vertices={self.vertex_count()}, edges={self.edge_count()})"
