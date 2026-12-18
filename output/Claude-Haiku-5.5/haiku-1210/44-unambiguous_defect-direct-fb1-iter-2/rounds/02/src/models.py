"""Graph data model for the subway network: ``Edge`` and ``Graph``.

Stations are identified by integer numbers that are assigned by the caller
(see ``subway_network.SubwayNetwork``). The graph is a weighted undirected graph
stored as adjacency lists.
"""

from typing import Dict, Iterator, List


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance between the stations in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("distance must be a number of meters")
        if distance < 0:
            raise ValueError("distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Attributes:
        station_lines: Mapping from station name to the list of line names that
            serve the station (transfer stations have more than one line).
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adj.keys())

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)

    def adjacent(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex`` (empty list if unknown)."""
        return self._adj.get(vertex, [])

    def edges(self) -> Iterator[Edge]:
        """Yield every edge exactly once."""
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    yield edge

    def num_vertices(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self) -> int:
        """Return the number of undirected edges."""
        return sum(1 for _ in self.edges())

    # ----- station information -------------------------------------------
    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the lines serving a station, removing duplicates while keeping order."""
        self.station_lines[station_name] = list(dict.fromkeys(str(line) for line in lines))

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
