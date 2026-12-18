"""Domain model classes for the subway fare calculation system."""

import sys
from dataclasses import dataclass, field
from typing import List, Optional


class Edge:
    """A weighted connection between two station numbers.

    Attributes:
        source: station number of the origin of the connection.
        dest: station number of the destination of the connection.
        distance: distance in meters (also used as the edge weight).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Each added edge is traversable in both directions: it is stored in the
    adjacency list of its source and, as an oriented copy, in the adjacency list
    of its destination. edge_count counts each added edge once.

    Station numbers are assigned by the caller (see subway_network.SubwayNetwork);
    the graph only stores numeric nodes and the edges leaving them.

    Attributes:
        station_lines: dict mapping station name -> list of line names serving it.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_node(self, node):
        """Ensure a node exists in the graph."""
        self._adjacency.setdefault(node, [])

    def add_edge(self, edge):
        """Add an edge that can be traversed in both directions."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(
                Edge(edge.dest, edge.source, edge.distance, edge.line)
            )
        self._edge_count += 1

    def adjacent(self, node):
        """Return the list of edges leaving the given node (oriented from node)."""
        return self._adjacency.get(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self):
        """Return the list of node identifiers."""
        return list(self._adjacency.keys())

    @property
    def node_count(self):
        """Number of nodes (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of edges added to the graph."""
        return self._edge_count

    def memory_usage_mb(self):
        """Rough estimate of the memory held by the graph structure, in megabytes."""
        total = sys.getsizeof(self._adjacency)
        for node, edges in self._adjacency.items():
            total += sys.getsizeof(node) + sys.getsizeof(edges)
            for edge in edges:
                total += sys.getsizeof(edge)
        return total / (1024 * 1024)


@dataclass
class Station:
    """A subway station."""
    name: str
    station_number: str
    is_transfer: bool = False


@dataclass
class Line:
    """A subway line."""
    name: str
    line_code: str = ""


@dataclass
class Connection:
    """A connection between two adjacent stations."""
    distance_meters: float
    is_bidirectional: bool = True


@dataclass
class Query:
    """A user route query."""
    origin_station: str
    destination_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class LineSegment:
    """A contiguous run of stations travelled on one line."""
    line: str
    stations: List[str] = field(default_factory=list)


@dataclass
class Transfer:
    """A transfer (line change) at a station."""
    station_name: str
    from_line: str
    to_line: str
    transfer_time_minutes: float = 5.0
    transfer_distance_meters: float = 0.0


@dataclass
class Route:
    """A computed route between two stations."""
    total_distance_meters: float
    mode: str
    transfer_count: int
    station_sequence: List[str]
    line_segments: List[LineSegment]
    transfers: List[Transfer]
    lines_used: List[str]


@dataclass
class PathSummary:
    """Key figures extracted from a route."""
    total_distance_meters: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Fare:
    """A computed fare."""
    amount_yuan: int


@dataclass
class FareTier:
    """A fare tier description."""
    min_distance_meters: int
    max_distance_meters: int
    base_fare_yuan: int
    increment_per_10km_yuan: int = 0


@dataclass
class Report:
    """A rendered report."""
    format: str
    content: str
