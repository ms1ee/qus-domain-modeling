"""
Core domain models and exception types for the Beijing Subway fare system.

The graph is a weighted directed graph. Each ``Edge`` may only be traversed in
its listed direction (source -> dest). Station numbers are assigned by the
caller (see ``network.SubwayNetwork``), not by ``Graph``.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class SubwayError(Exception):
    """Base class for all application-level errors."""


class DataError(SubwayError):
    """Raised when subway data cannot be loaded or is malformed."""


class DataUpdateError(SubwayError):
    """Raised when a data update request cannot be applied."""


class InvalidQueryError(SubwayError):
    """Raised when user input is malformed or logically invalid."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be resolved to any known station."""

    def __init__(self, name, role="Starting"):
        self.name = name
        self.role = role
        super().__init__(
            f"{role} station '{name}' does not exist, please check the station name"
        )


class PathNotFoundError(SubwayError):
    """Raised when no route exists between two stations under the constraints."""


# ---------------------------------------------------------------------------
# Graph primitives
# ---------------------------------------------------------------------------

class Edge:
    """
    A directed, weighted connection between two adjacent stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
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
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance:.0f} m, {self.line!r})"


class Graph:
    """
    Weighted directed graph with adjacency lists.

    Vertices are station numbers. ``station_lines`` maps station names to the
    list of lines serving that station, which is used for transfer detection
    and reporting.
    """

    def __init__(self):
        self._adjacency = {}          # station number -> list[Edge]
        self.station_lines = {}       # station name -> list[str]

    # -- vertices -----------------------------------------------------------

    def add_vertex(self, number):
        """Ensure a vertex (station number) exists in the graph."""
        self._adjacency.setdefault(number, [])

    def has_vertex(self, number):
        """Return True if the station number is a vertex of the graph."""
        return number in self._adjacency

    def vertices(self):
        """Return a list of all station numbers."""
        return list(self._adjacency.keys())

    @property
    def num_vertices(self):
        """Number of vertices (stations)."""
        return len(self._adjacency)

    # -- edges --------------------------------------------------------------

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)

    def adjacent(self, number):
        """Return the outgoing edges of a station number."""
        return self._adjacency.get(number, [])

    def edges(self):
        """Yield every edge in the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    @property
    def num_edges(self):
        """Total number of directed edges."""
        return sum(len(edge_list) for edge_list in self._adjacency.values())

    def find_edges(self, source, dest, line=None):
        """Return all edges from ``source`` to ``dest`` (optionally on ``line``)."""
        return [
            edge for edge in self.adjacent(source)
            if edge.dest == dest and (line is None or edge.line == line)
        ]

    def update_edge_distance(self, source, dest, distance, line=None):
        """
        Update the distance of matching edges.

        Returns:
            int: Number of edges updated.
        """
        count = 0
        for edge in self.adjacent(source):
            if edge.dest == dest and (line is None or edge.line == line):
                edge.distance = float(distance)
                count += 1
        return count

    # -- station line membership -------------------------------------------

    def set_station_lines(self, station_name, lines):
        """Set the lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(line for line in lines if line))

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))


# ---------------------------------------------------------------------------
# Domain entities
# ---------------------------------------------------------------------------

@dataclass
class Station:
    """A subway station."""
    name: str
    number: str
    is_transfer: bool = False


@dataclass
class TransferStation(Station):
    """A multi-line interchange station with an associated transfer time."""
    transfer_time_minutes: float = 5.0


@dataclass
class Line:
    """A subway line."""
    name: str
    line_id: str


@dataclass
class Query:
    """A passenger query."""
    raw_input: str
    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Route:
    """A computed route through the network."""
    station_sequence: List[str]
    total_distance_meters: float
    transfer_count: int
    mode: str
    edges: List[Edge] = field(default_factory=list)
    transfer_stations: List[Tuple[str, List[str]]] = field(default_factory=list)
    lines_used: List[str] = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""
    total_distance_meters: int
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class IntegrityCheckResult:
    """Outcome of a data integrity check."""
    passed: bool = True
    messages: List[str] = field(default_factory=list)

    def add_error(self, message):
        """Record an error; the check fails."""
        self.passed = False
        self.messages.append(f"ERROR: {message}")

    def add_warning(self, message):
        """Record a warning; the check still passes."""
        self.messages.append(f"WARNING: {message}")

    def add_info(self, message):
        """Record an informational message."""
        self.messages.append(f"INFO: {message}")


@dataclass
class PathReport:
    """A rendered path report."""
    format: str
    content: str
    output_file: Optional[str] = None
