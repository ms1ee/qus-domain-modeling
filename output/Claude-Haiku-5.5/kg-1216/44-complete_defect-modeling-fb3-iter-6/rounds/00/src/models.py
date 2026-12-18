"""Graph data structures: weighted undirected graph of subway stations."""

from __future__ import annotations


class Edge:
    """An undirected weighted connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual distance in meters (also used as the edge weight).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str) -> None:
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def other(self, vertex: str) -> str:
        """Return the endpoint opposite to the given vertex."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller. Station names map to their
    serving lines through ``station_lines``.
    """

    def __init__(self) -> None:
        self._adjacency: dict[str, list[Edge]] = {}
        self._edges: list[Edge] = []
        self.station_lines: dict[str, list[str]] = {}

    def add_vertex(self, vertex: str) -> None:
        """Add a vertex (station number) if it is not yet present."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex: str) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints when necessary."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex: str) -> list[Edge]:
        """Return the edges incident to a vertex."""
        return self._adjacency.get(vertex, [])

    def vertices(self) -> list[str]:
        """Return all vertex identifiers."""
        return list(self._adjacency.keys())

    def edges(self) -> list[Edge]:
        """Return all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def vertex_count(self) -> int:
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        return len(self._edges)

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Record the lines serving a station (duplicates removed, order preserved)."""
        unique: list[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name: str) -> list[str]:
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))
