"""Domain model classes: stations, lines, graph edges, graph, queries, paths and reports."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Station:
    """A subway station. ``id`` is the graph node number, ``number`` its display code."""

    id: int
    name: str
    number: str


@dataclass
class Line:
    """A subway line identified by its name (e.g. "Line 1") and a short code."""

    name: str
    code: str


class Edge:
    """An undirected weighted connection between two station numbers on one line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual inter-station distance in meters.
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("an edge cannot connect a station to itself")
        distance = float(distance)
        if distance <= 0:
            raise ValueError("edge distance must be positive")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is not ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers (integers) are assigned by the caller. Each edge is stored
    in the adjacency lists of both of its endpoints, so the same ``Edge``
    object is shared between them and updates are seen from both sides.

    Attributes:
        adjacency_list: dict mapping station number -> list of incident Edge objects.
        station_lines: dict mapping station name -> list of line names serving it.
    """

    def __init__(self):
        self.adjacency_list = {}
        self.station_lines = {}

    @property
    def station_count(self):
        """Number of station vertices in the graph."""
        return len(self.adjacency_list)

    def add_vertex(self, number):
        """Ensure a vertex with station number ``number`` exists."""
        self.adjacency_list.setdefault(number, [])

    def has_vertex(self, number):
        """Return True if the station number is a vertex of the graph."""
        return number in self.adjacency_list

    def set_station_lines(self, station_name, lines):
        """Set the lines serving a station, removing duplicates while keeping order."""
        unique = []
        for line in lines:
            if line and line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name):
        """Return a copy of the line names serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoint vertices if necessary."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge)

    def adjacent(self, number):
        """Return the list of edges incident to station ``number`` (no copy is made)."""
        return self.adjacency_list.get(number, [])

    def vertices(self):
        """Return the list of station numbers in the graph."""
        return list(self.adjacency_list.keys())

    def edges(self):
        """Return every distinct edge in the graph exactly once."""
        seen = set()
        result = []
        for incident in self.adjacency_list.values():
            for edge in incident:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result


@dataclass
class Query:
    """A user fare/path query with optional routing constraints."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Transfer:
    """A line change occurring at a station along a path."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class FareRule:
    """A fare tier: distances (km) up to ``max_distance_km`` cost ``fare_yuan``."""

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


@dataclass
class Path:
    """The result of a path calculation, including derived fare and summary data."""

    station_sequence: list = field(default_factory=list)
    total_distance_meters: float = 0.0
    transfer_count: int = 0
    estimated_time_minutes: float = 0.0
    fare_yuan: int = 0
    edges: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    lines: list = field(default_factory=list)


@dataclass
class Report:
    """A rendered report in a given format (e.g. "text" or "json")."""

    format: str
    content: str
