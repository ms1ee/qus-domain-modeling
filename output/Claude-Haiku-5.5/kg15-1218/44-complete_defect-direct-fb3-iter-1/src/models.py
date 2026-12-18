"""Graph data models used by the subway network.

Station numbers (integers) are assigned by the caller (see ``data_manager``),
not by ``Graph`` itself. ``Graph`` stores an undirected weighted adjacency list.
"""

from typing import Dict, List


class Edge:
    """A weighted connection between two stations on a subway line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str):
        if distance < 0:
            raise ValueError("Edge distance must not be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other_end(self, vertex: int) -> int:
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
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph represented by adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of lines serving it.
            Stations served by more than one line are transfer stations.
    """

    def __init__(self):
        self._adj: Dict[int, List[Edge]] = {}
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex: int) -> None:
        """Ensure a vertex exists in the graph (possibly isolated)."""
        self._adj.setdefault(vertex, [])

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge; it is visible from both endpoints."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def neighbors(self, vertex: int) -> List[Edge]:
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adj.keys())

    def edges(self) -> List[Edge]:
        """Return each undirected edge exactly once."""
        seen = set()
        result: List[Edge] = []
        for edge_list in self._adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    @property
    def num_vertices(self) -> int:
        return len(self._adj)

    @property
    def num_edges(self) -> int:
        return self._edge_count

    def is_transfer_station(self, station_name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(set(self.station_lines.get(station_name, []))) > 1
