"""Domain models used across the subway fare system.

Contains the weighted undirected graph structure (``Graph`` and ``Edge``)
together with simple data holders for stations, lines, routes, fares and
integrity reports.
"""

from dataclasses import dataclass, field
from typing import List


class Edge:
    """A weighted, directed half-edge stored in an adjacency list.

    Attributes:
        source: Station number of the edge origin.
        dest: Station number of the edge destination.
        distance: Physical distance in meters.
        line: Name of the subway line the edge belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path computations (equals distance)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph represented with adjacency lists.

    Station numbers are assigned by the caller. Each undirected edge is stored
    as two mirrored ``Edge`` objects so that ``adj[v]`` always lists edges
    leaving ``v``.

    Attributes:
        adj: dict mapping station number -> list of outgoing ``Edge`` objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}
        self._edge_count = 0

    def add_vertex(self, vertex):
        """Ensure a vertex (station number) exists in the graph."""
        self.adj.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (used for transfer detection)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge between two stations.

        Args:
            edge: An ``Edge`` whose source and dest are station numbers.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        self.adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1

    def adjacent(self, vertex):
        """Return the list of edges leaving ``vertex`` (empty if unknown)."""
        return self.adj.get(vertex, [])

    def vertices(self):
        """Return the list of station numbers present in the graph."""
        return list(self.adj.keys())

    @property
    def vertex_count(self):
        """Number of vertices (stations) in the graph."""
        return len(self.adj)

    @property
    def edge_count(self):
        """Number of undirected edges added to the graph."""
        return self._edge_count

    @property
    def is_undirected(self):
        """The subway graph is always undirected."""
        return True


@dataclass
class Station:
    """A subway station."""

    name: str
    number: int
    is_transfer: bool = False


@dataclass
class Line:
    """A subway line."""

    name: str
    code: str


@dataclass
class FareTier:
    """A distance band of the fare table."""

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations travelled on one line."""

    start_station: str
    end_station: str
    distance_meters: float
    line: str


@dataclass
class Route:
    """A complete computed route with its derived metrics."""

    station_sequence: List[str]
    segments: List[RouteSegment]
    total_distance_meters: float
    transfer_count: int
    transfer_stations: List[str]
    lines: List[str]
    estimated_time_minutes: float
    fare_yuan: int


@dataclass
class PathSummary:
    """Key information extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class DataIntegrityReport:
    """Result of a data integrity check."""

    passed: bool
    issues: List[str] = field(default_factory=list)
