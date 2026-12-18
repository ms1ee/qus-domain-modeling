"""Core graph data structures: weighted edges and an undirected graph.

Station numbers (vertices) are assigned by the caller (see ``network.py``),
not by ``Graph`` itself.
"""

from __future__ import annotations

from typing import Iterable


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        weight: Actual inter-station distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self) -> float:
        """Alias of ``weight`` (distance in meters)."""
        return self.weight

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (
            f"Edge({self.source}, {self.dest}, distance={self.weight}, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station (transfer stations have several lines).
    """

    def __init__(self) -> None:
        self._adj: dict[int, list[Edge]] = {}
        self._edge_count = 0
        self.station_lines: dict[str, list[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def contains_vertex(self, vertex: int) -> bool:
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adj

    def vertices(self) -> list[int]:
        """Return all vertex numbers."""
        return list(self._adj.keys())

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge (it is stored in both endpoints' lists)."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def adj(self, vertex: int) -> list[Edge]:
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adj.get(vertex, [])

    def edges_between(self, u: int, v: int) -> list[Edge]:
        """Return all edges connecting ``u`` and ``v``."""
        return [e for e in self._adj.get(u, []) if e.other(u) == v]

    def num_edges(self) -> int:
        """Return the number of undirected edges."""
        return self._edge_count

    # ----- station line metadata --------------------------------------------
    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Replace the list of lines serving a station."""
        unique: list[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name: str) -> list[str]:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
