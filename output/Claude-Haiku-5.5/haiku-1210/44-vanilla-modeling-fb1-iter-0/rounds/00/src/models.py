"""Core domain models for the Beijing Subway fare system.

Contains the weighted undirected graph (``Graph`` / ``Edge``) used by the
path calculation module, plus plain data records (``Query``, ``Transfer``,
``LineSegment``, ``Path``) passed between the service layers.
"""

import re
from dataclasses import dataclass, field


def normalize_line(line) -> str:
    """Return a canonical form of a line name for case- and space-insensitive comparison."""
    return re.sub(r"\s+", "", str(line)).casefold()


class Edge:
    """An undirected connection between two stations served by one subway line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the graph weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """The edge weight used by shortest-path algorithms (distance in meters)."""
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
        raise ValueError(f"Vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph represented with adjacency lists.

    Vertices are station numbers assigned by the caller. The graph also keeps
    ``station_lines``, a mapping from station name to the lines serving it,
    which is used to detect transfer stations.
    """

    def __init__(self):
        self._adjacency = {}      # station number -> list[Edge]
        self._edges = []          # all edges, each stored once
        self.station_lines = {}   # station name -> list[str]

    def add_vertex(self, vertex):
        """Register a vertex (station number) without edges, if not already present."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (station names are the keys)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
            ValueError: If the edge weight is negative.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adjacency.get(vertex, [])

    def vertices(self):
        """Return the list of all vertices."""
        return list(self._adjacency.keys())

    def edges(self):
        """Return the list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def vertex_count(self) -> int:
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        return len(self._edges)


@dataclass
class Query:
    """A passenger query: origin, destination and query options."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: int = None
    line_preference: str = None
    output_format: str = "text"


@dataclass
class Transfer:
    """A line change occurring at a station along a path."""

    sequence_number: int
    station: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A consecutive run of stations travelled on the same line."""

    line: str
    stations: list = field(default_factory=list)
    distance_m: float = 0.0


@dataclass
class Path:
    """A computed route through the network.

    Attributes:
        station_names: Ordered list of station names from start to end.
        edges: Ordered list of ``Edge`` objects traversed.
        segments: Line segments of the route.
        transfers: Transfers (line changes) along the route.
        mode: Query mode used to compute the route.
    """

    station_names: list
    edges: list
    segments: list
    transfers: list
    mode: str

    @property
    def total_distance_m(self) -> float:
        """Total route length in meters."""
        return float(sum(edge.distance for edge in self.edges))

    @property
    def transfer_count(self) -> int:
        """Number of line changes on the route."""
        return len(self.transfers)

    @property
    def lines(self) -> list:
        """Unique line names involved in the route, in order of first use."""
        result = []
        for segment in self.segments:
            if segment.line not in result:
                result.append(segment.line)
        return result
