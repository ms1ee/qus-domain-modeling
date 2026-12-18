"""Graph data structures: weighted undirected subway graph and its edges."""

from __future__ import annotations


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual distance between the stations in meters.
        line: name of the subway line the segment belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by the shortest-path algorithm (equal to the distance)."""
        return self.distance

    @weight.setter
    def weight(self, value: float) -> None:
        self.distance = value

    def other_end(self, station: int) -> int:
        """Return the endpoint opposite to `station`.

        Raises:
            ValueError: if `station` is not an endpoint of this edge.
        """
        if station == self.source:
            return self.dest
        if station == self.dest:
            return self.source
        raise ValueError(f"station {station} is not an endpoint of edge {self!r}")

    def __repr__(self) -> str:
        return (
            f"Edge(source={self.source}, dest={self.dest}, "
            f"distance={self.distance}, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers (vertices) are assigned by the caller. The graph also
    keeps a mapping from station names to the lines serving them.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self) -> None:
        self._adj: dict[int, list[Edge]] = {}
        self._edges: list[Edge] = []
        self.station_lines: dict[str, list[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> list[int]:
        """Return all vertices (station numbers)."""
        return list(self._adj)

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating missing endpoints automatically.

        Raises:
            ValueError: if the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex: int) -> list[Edge]:
        """Return the edges incident to `vertex` (empty list if unknown)."""
        return list(self._adj.get(vertex, []))

    def edges(self) -> list[Edge]:
        """Return all edges of the graph once each."""
        return list(self._edges)

    def num_edges(self) -> int:
        """Return the number of undirected edges."""
        return len(self._edges)

    def find_edges(self, a: int, b: int) -> list[Edge]:
        """Return all edges joining stations `a` and `b` (in either direction)."""
        return [
            e for e in self._adj.get(a, [])
            if (e.source == a and e.dest == b) or (e.source == b and e.dest == a)
        ]

    def update_edge_distance(
        self, a: int, b: int, distance: float, line: str | None = None
    ) -> int:
        """Update the distance of edges between `a` and `b`.

        Args:
            a, b: station numbers.
            distance: new distance in meters.
            line: if given, only edges on this line are updated.

        Returns:
            The number of edges updated.
        """
        count = 0
        for edge in self.find_edges(a, b):
            if line is None or edge.line == line:
                edge.distance = distance
                count += 1
        return count

    # ----- station metadata --------------------------------------------------
    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Associate a station name with the lines serving it."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> list[str]:
        """Return the lines serving a station name (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
