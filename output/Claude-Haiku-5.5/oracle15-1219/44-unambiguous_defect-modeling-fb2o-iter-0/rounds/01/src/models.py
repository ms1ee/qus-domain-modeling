"""Core data models for the Beijing Subway fare calculation system.

This module contains the weighted undirected graph used for path finding,
as well as the plain data classes describing stations, lines, routes,
queries, summaries and reports.
"""

from dataclasses import dataclass, field
from typing import Optional


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number of the origin end.
        dest: Station number of the destination end.
        distance: Distance in meters (also used as the edge weight).
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equals distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Stations are identified by integer station numbers, which are assigned by
    the caller (see ``network.SubwayNetwork``). Each undirected edge is stored
    as two directed adjacency entries so that neighbour lookup is O(degree).

    Attributes:
        station_lines: Mapping of station name to the list of line names it serves.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected connections (edges) in the graph."""
        return self._edge_count

    def add_node(self, node):
        """Ensure a station number exists as a node in the graph."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the station number is a node of the graph."""
        return node in self._adjacency

    def set_station_lines(self, station_name, lines):
        """Record the lines served by a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge between two stations.

        Args:
            edge: An Edge whose source and dest are station numbers.

        Raises:
            ValueError: If the distance is negative.
        """
        if edge.distance < 0:
            raise ValueError("Edge distance must not be negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1

    def neighbors(self, node):
        """Return the list of outgoing Edge objects from a station number."""
        return self._adjacency.get(node, [])

    def nodes(self):
        """Return the list of all station numbers in the graph."""
        return list(self._adjacency.keys())

    def edges(self):
        """Return each undirected edge exactly once (oriented with source < dest)."""
        result = []
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                if edge.source < edge.dest:
                    result.append(edge)
        return result


@dataclass
class Station:
    """A subway station."""

    station_id: str
    name: str
    number: int
    is_transfer_station: bool = False


@dataclass
class Line:
    """A subway line."""

    name: str
    code: str


@dataclass
class RouteSegment:
    """A contiguous part of a route travelled on one line."""

    line_name: str
    distance_m: float
    station_count: int


@dataclass
class Transfer:
    """A line change at a station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """A complete travel route between two stations."""

    station_sequence: list
    total_distance_m: float
    transfer_count: int
    involved_lines: list
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Query:
    """A user path query."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class PathReport:
    """A rendered path report."""

    format: str
    content: str
    output_file: Optional[str] = None
