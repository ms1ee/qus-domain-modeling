"""Core domain models for the Beijing Subway fare calculation system.

Contains the graph structures (Edge, Graph) used by the path search and the
dataclasses describing stations, lines, transfers, routes and queries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

# Default time spent on a single interchange, in minutes.
DEFAULT_TRANSFER_TIME_MINUTES = 4.0


class Edge:
    """An undirected connection between two stations.

    Attributes:
        source: Station number of the origin end of the connection.
        dest: Station number of the destination end of the connection.
        distance: Actual distance between the stations in meters.
        line: Name of the subway line operating the connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path search (equal to the distance in meters)."""
        return self.distance

    def reversed(self):
        """Return a copy of this edge pointing in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Stations are identified by integer numbers assigned by the caller
    (see ``network.SubwayNetwork``). Each undirected connection is stored as
    two directed ``Edge`` objects, one in each endpoint's adjacency list.

    Attributes:
        adjacency_list: dict mapping station number -> list of Edge.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adjacency_list = {}
        self.station_lines = {}
        self._edge_count = 0

    @property
    def vertex_count(self):
        """Number of stations (vertices) in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self):
        """Number of undirected connections (edges) in the graph."""
        return self._edge_count

    def add_vertex(self, vertex):
        """Add a station number to the graph if it is not already present."""
        self.adjacency_list.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the station number exists in the graph."""
        return vertex in self.adjacency_list

    def set_station_lines(self, station_name, lines):
        """Set the list of subway lines serving a station.

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected connection between two stations.

        Args:
            edge: Edge whose source and dest are station numbers.
        """
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def neighbors(self, vertex):
        """Return the list of outgoing edges of a station (empty if unknown)."""
        return self.adjacency_list.get(vertex, [])

    def edges_between(self, a, b):
        """Return all edges from station ``a`` directly to station ``b``."""
        return [edge for edge in self.adjacency_list.get(a, []) if edge.dest == b]

    def iter_undirected_edges(self):
        """Yield each undirected connection exactly once.

        The edge yielded is the copy stored under its smaller endpoint number.
        """
        for source, edges in self.adjacency_list.items():
            for edge in edges:
                if source < edge.dest:
                    yield edge


@dataclass
class Station:
    """Descriptive information about a station."""

    name: str
    station_id: str
    is_transfer_station: bool = False


@dataclass
class Line:
    """Descriptive information about a subway line."""

    name: str
    line_id: str
    station_sequence: list = field(default_factory=list)


@dataclass
class Transfer:
    """An interchange between two lines at a station."""

    station_name: str
    from_line: str
    to_line: str
    transfer_time_minutes: float = DEFAULT_TRANSFER_TIME_MINUTES


@dataclass
class RouteSegment:
    """A continuous run of stations on a single line."""

    line_name: str
    start_station: str
    end_station: str
    station_count: int
    distance_m: float


@dataclass
class Route:
    """A complete travel route with its summary information."""

    station_sequence: list
    total_distance_m: float
    transfer_count: int
    involved_lines: list
    estimated_time_minutes: float
    mode: str
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    fare_yuan: int = 0


@dataclass
class Query:
    """A passenger query: origin, destination and the settings used."""

    origin: str
    destination: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
