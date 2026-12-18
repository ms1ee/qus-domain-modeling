"""Core graph data models for the subway network.

Stations are identified by integer numbers assigned by the caller (see
DataManager). The Graph stores an undirected weighted adjacency structure.
"""

from typing import Dict, Iterator, List


class Edge:
    """An undirected weighted connection between two stations.

    Attributes:
        source: Number of the first station endpoint.
        dest: Number of the second station endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equal to distance in meters)."""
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
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Attributes:
        adjacency: Mapping station number -> list of incident Edge objects.
        station_lines: Mapping station name -> list of line names serving it.
    """

    def __init__(self) -> None:
        self.adjacency: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, number: int) -> None:
        """Ensure a station number exists as a vertex of the graph."""
        self.adjacency.setdefault(number, [])

    def has_vertex(self, number: int) -> bool:
        """Return True if the station number is a vertex of the graph."""
        return number in self.adjacency

    def vertices(self) -> List[int]:
        """Return all station numbers in the graph."""
        return list(self.adjacency.keys())

    def vertex_count(self) -> int:
        """Return the number of vertices."""
        return len(self.adjacency)

    # ----- station line information --------------------------------------
    def set_station_lines(self, station_name: str, lines) -> None:
        """Set the (deduplicated, ordered) list of lines serving a station."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def lines_of(self, station_name: str) -> List[str]:
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating missing endpoint vertices.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge)

    def neighbors(self, number: int) -> List[Edge]:
        """Return the list of edges incident to a station number."""
        return self.adjacency.get(number, [])

    def edges(self) -> Iterator[Edge]:
        """Yield every undirected edge exactly once."""
        for vertex, incident in self.adjacency.items():
            for edge in incident:
                if edge.source == vertex:
                    yield edge

    def edge_count(self) -> int:
        """Return the number of undirected edges."""
        return sum(1 for _ in self.edges())

    def edges_between(self, a: int, b: int) -> List[Edge]:
        """Return all edges directly connecting stations ``a`` and ``b``."""
        return [edge for edge in self.adjacency.get(a, []) if edge.other(a) == b]
