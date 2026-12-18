"""Core data models: Edge, Graph, Transfer, Segment, Route and Query."""

from dataclasses import dataclass, field
from datetime import datetime


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (the distance in meters)."""
        return self.distance

    def reversed(self):
        """Return the same edge traversed in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller (see ``subway_network``).
    Each undirected edge is stored once in each endpoint's adjacency list.

    Attributes:
        adjacency: dict mapping station number -> list[Edge] leaving that node.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adjacency = {}
        self.station_lines = {}
        self._edge_count = 0

    @property
    def node_count(self):
        """Number of nodes (stations) in the graph."""
        return len(self.adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges in the graph."""
        return self._edge_count

    def add_node(self, node):
        """Add a node if it does not already exist."""
        self.adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self.adjacency

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge, registering it in both adjacency lists.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not supported")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def neighbors(self, node):
        """Return the list of edges leaving ``node`` (empty list if unknown)."""
        return self.adjacency.get(node, [])

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self.adjacency)


@dataclass
class Transfer:
    """A line change at a station along a route."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Segment:
    """A consecutive run of stations travelled on the same line."""

    line: str
    stations: list = field(default_factory=list)


@dataclass
class Route:
    """A computed journey from a start station to an end station.

    Attributes:
        station_sequence: Ordered station names from start to end.
        total_distance_meters: Sum of the segment distances in meters.
        transfer_count: Number of line changes.
        estimated_time_minutes: Estimated travel time in minutes.
        transfers: List of Transfer records.
        segments: List of Segment records (per-line station runs).
        edges: Edges traversed, in order.
    """

    station_sequence: list
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    transfers: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    edges: list = field(default_factory=list)

    @property
    def lines_involved(self):
        """Ordered list of unique line names used by the route."""
        lines = []
        for segment in self.segments:
            if segment.line not in lines:
                lines.append(segment.line)
        return lines


@dataclass
class Query:
    """A passenger query for a route."""

    start_station: str
    end_station: str
    mode: str
    timestamp: datetime = field(default_factory=datetime.now)
