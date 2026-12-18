"""Core domain models for the Beijing Subway fare system.

Contains the weighted undirected graph structures (Edge, Graph), descriptive
entities (Station, Line), and the query/result records used by the rest of
the application.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Station:
    """A subway station identified by its name and a stable identifier."""

    name: str
    station_id: str
    is_transfer_station: bool = False


@dataclass
class Line:
    """A subway line with its name, code and ordered list of station names."""

    name: str
    line_code: str
    station_sequence: List[str] = field(default_factory=list)


class Edge:
    """An undirected weighted connection between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("An edge cannot connect a station to itself")
        if distance < 0:
            raise ValueError("Edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equal to distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph using adjacency lists.

    Station numbers (vertices) are assigned by the caller. The graph also keeps
    a mapping from station names to the lines serving them.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    def add_vertex(self, vertex: int) -> None:
        """Ensure ``vertex`` exists in the graph."""
        self._adjacency.setdefault(vertex, [])

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines that serve ``station_name``."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return the lines serving ``station_name`` (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def adjacent_edges(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adjacency

    def vertices(self) -> List[int]:
        """Return all vertex numbers in ascending order."""
        return sorted(self._adjacency)

    def edges(self) -> List[Edge]:
        """Return a copy of the list of all edges."""
        return list(self._edges)

    @property
    def node_count(self) -> int:
        """Number of vertices."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges."""
        return len(self._edges)

    @property
    def is_undirected(self) -> bool:
        """The graph is always undirected."""
        return True


@dataclass
class LineSegment:
    """A contiguous run of stations travelled on a single line."""

    line: str
    stations: List[str] = field(default_factory=list)


@dataclass
class TransferPoint:
    """A station where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Query:
    """A user query describing the origin, destination and options."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Path:
    """The result of a route calculation together with derived fare and summary data."""

    station_sequence: List[str] = field(default_factory=list)
    total_distance_meters: float = 0.0
    transfer_count: int = 0
    estimated_time_minutes: float = 0.0
    involved_lines: List[str] = field(default_factory=list)
    segments: List[LineSegment] = field(default_factory=list)
    transfers: List[TransferPoint] = field(default_factory=list)
    fare_yuan: int = 0


@dataclass
class Report:
    """A rendered report in a specific format."""

    format: str
    content: str
