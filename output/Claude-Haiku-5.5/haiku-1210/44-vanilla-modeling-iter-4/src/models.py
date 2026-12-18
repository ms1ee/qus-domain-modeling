"""Core domain models: graph structures, stations, transfers and routes."""

import sys
from dataclasses import dataclass, field


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = str(line)

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}-{self.dest}, {self.distance:.0f}m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller (see ``SubwayNetwork``).
    The graph also keeps a ``station_lines`` mapping from station name to the
    list of lines serving that station.
    """

    def __init__(self):
        self._adjacency = {}
        self.station_lines = {}
        self._edge_count = 0

    def add_vertex(self, vertex):
        """Add a vertex if it is not already present."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adjacency)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (duplicates removed, order kept)."""
        unique = list(dict.fromkeys(str(line) for line in lines))
        self.station_lines[station_name] = unique

    def add_edge(self, edge):
        """Add an undirected edge; it is visible from both endpoints.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def edges(self):
        """Return each undirected edge exactly once."""
        seen = set()
        result = []
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    @property
    def node_count(self):
        """Number of vertices (stations)."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges (connections)."""
        return self._edge_count

    def memory_usage_mb(self):
        """Estimate the memory footprint of the graph structure in megabytes."""
        total = sys.getsizeof(self._adjacency)
        for vertex, edge_list in self._adjacency.items():
            total += sys.getsizeof(vertex) + sys.getsizeof(edge_list)
        seen = set()
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    total += sys.getsizeof(edge)
        return total / (1024 * 1024)


@dataclass
class Station:
    """A subway station."""

    station_id: str
    number: int
    name: str
    is_transfer_station: bool = False


@dataclass
class Transfer:
    """A line change at a station.

    Attributes:
        station_name: Name of the interchange station.
        from_line: Line the passenger arrives on.
        to_line: Line the passenger continues on.
        transfer_time_min: Estimated time spent transferring, in minutes.
        transfer_distance_m: Walking distance for the transfer, in meters.
    """

    station_name: str
    from_line: str
    to_line: str
    transfer_time_min: float = 5.0
    transfer_distance_m: float = 0.0


@dataclass
class Route:
    """The result of a path query."""

    stations: list
    edges: list
    total_distance: float
    transfer_count: int
    estimated_time: float
    composite_score: float
    lines: list
    transfers: list = field(default_factory=list)
    fare: int = 0
