"""Core domain models: graph primitives, queries, routes and summaries."""

from dataclasses import dataclass, field
from typing import List, Optional


class Edge:
    """Undirected weighted connection between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as weight).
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
        """Edge weight used by shortest-path algorithms (equals distance)."""
        return self.distance

    def other_end(self, node):
        """Return the endpoint of this edge that is not ``node``."""
        return self.dest if node == self.source else self.source

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Station numbers are assigned by the caller (see SubwayNetwork).
    ``station_lines`` maps station names to the lines serving them.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}

    @property
    def node_count(self):
        """Number of nodes (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges added to the graph."""
        return self._edge_count

    def add_node(self, node):
        """Add a node if it does not already exist."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adjacency.keys())

    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoint nodes."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, node):
        """Return the list of edges incident to ``node``."""
        return self._adjacency.get(node, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))


@dataclass
class Query:
    """A user query after validation."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Segment:
    """A contiguous run of stations travelled on one line."""

    line: str
    start_station: str
    end_station: str
    distance_m: float
    station_count: int


@dataclass
class TransferPoint:
    """A station where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """Computed route with fare and summary information."""

    start_station: str
    end_station: str
    station_names: List[str]
    total_distance_m: float
    transfer_count: int
    estimated_time_min: float
    fare: int
    lines: List[str] = field(default_factory=list)
    segments: List[Segment] = field(default_factory=list)
    transfers: List[TransferPoint] = field(default_factory=list)
