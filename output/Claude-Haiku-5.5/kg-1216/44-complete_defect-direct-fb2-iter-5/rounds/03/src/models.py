"""Graph data structures used to model the Beijing Subway network.

The graph is undirected and weighted. Station numbers (integers) are assigned
by the caller; the Graph only stores them as vertices.
"""

from typing import Dict, List, Optional


class Edge:
    """An undirected weighted connection between two stations.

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
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge that is opposite to ``vertex``.

        Raises:
            ValueError: if ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge({self.source}, {self.dest}, distance={self.distance}, "
                f"line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            that serve the station (transfer stations have several lines).
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station, removing duplicates while keeping order."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex: int) -> List[Edge]:
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adj.keys())

    def edges(self) -> List[Edge]:
        """Return all edges (each undirected edge appears once)."""
        return list(self._edges)

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self) -> int:
        """Return the number of undirected edges."""
        return len(self._edges)

    def find_edge(self, u: int, v: int, line: Optional[str] = None) -> Optional[Edge]:
        """Return the first edge between u and v (optionally on a given line)."""
        for edge in self.adj(u):
            if edge.other(u) == v and (line is None or edge.line == line):
                return edge
        return None
