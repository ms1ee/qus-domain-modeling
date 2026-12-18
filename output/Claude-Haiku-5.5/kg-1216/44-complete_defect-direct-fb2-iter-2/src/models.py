"""Graph data structures used to model the Beijing Subway network."""
from __future__ import annotations


class Edge:
    """An undirected, weighted connection between two stations served by one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by shortest-path algorithms (equal to the distance in meters)."""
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
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph represented with adjacency lists.

    Station numbers are assigned by the caller (see ``data_manager.SubwayNetwork``);
    the graph only manages vertices, edges and the station-to-line mapping.

    Attributes:
        graph: Adjacency dictionary mapping a station number to the list of incident Edges.
        station_lines: Mapping from station name to the list of lines serving it.
    """

    def __init__(self) -> None:
        self.graph: dict[int, list[Edge]] = {}
        self.station_lines: dict[str, list[str]] = {}

    # ----------------------------------------------------------------- vertices
    def add_vertex(self, vertex: int) -> None:
        """Ensure that ``vertex`` exists in the graph."""
        self.graph.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if ``vertex`` is a node of the graph."""
        return vertex in self.graph

    def vertices(self) -> list[int]:
        """Return all station numbers in the graph."""
        return list(self.graph.keys())

    @property
    def num_vertices(self) -> int:
        """Number of stations (vertices) in the graph."""
        return len(self.graph)

    # -------------------------------------------------------------- station data
    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Set the lines serving a station, removing duplicates while keeping order."""
        unique: list[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ----------------------------------------------------------------- edges
    def add_edge(self, edge: Edge) -> None:
        """Insert an undirected edge; both endpoints are added as vertices if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.graph[edge.source].append(edge)
        if edge.source != edge.dest:
            self.graph[edge.dest].append(edge)

    def adj(self, vertex: int) -> list[Edge]:
        """Return the incident edges of ``vertex`` (empty list if unknown)."""
        return self.graph.get(vertex, [])

    def edges(self) -> list[Edge]:
        """Return every distinct edge of the graph exactly once."""
        seen: set[int] = set()
        result: list[Edge] = []
        for edge_list in self.graph.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    @property
    def num_edges(self) -> int:
        """Number of distinct edges in the graph."""
        return len(self.edges())
