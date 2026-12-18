"""Core domain models and error types for the Beijing Subway fare system."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Error types (user-facing query errors)
# ---------------------------------------------------------------------------

class QueryError(Exception):
    """Base class for errors that should be reported to the user."""


class InputFormatError(QueryError):
    """Raised when the query text does not follow the expected format."""


class UnknownStationError(QueryError):
    """Raised when a station name cannot be matched to any known station."""


class SameStationError(QueryError):
    """Raised when the starting and ending stations are identical."""


class PathNotFoundError(QueryError):
    """Raised when no path satisfies the query constraints."""


# ---------------------------------------------------------------------------
# Graph structures
# ---------------------------------------------------------------------------

class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: int, line: str):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Weight of the edge used by path algorithms (equals the distance)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source!r}->{self.dest!r}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as an adjacency list.

    Adding an edge registers it in both directions, so the subway can be
    traversed either way along a connection. Station numbers are assigned by
    the caller; the graph only manages nodes and edges. ``station_lines`` maps
    station names to the lines they belong to, which is used for transfer
    detection and reporting.
    """

    def __init__(self):
        self._adjacency: Dict[str, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    # -- node management ----------------------------------------------------

    def add_node(self, node: str) -> None:
        """Register a station number as a node (no-op if already present)."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node: str) -> bool:
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self) -> List[str]:
        """Return all node (station number) identifiers."""
        return list(self._adjacency.keys())

    @property
    def node_count(self) -> int:
        """Number of nodes in the graph."""
        return len(self._adjacency)

    # -- edge management ----------------------------------------------------

    def _add_directed(self, edge: Edge) -> None:
        """Insert one directed edge unless an identical one already exists."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        for existing in self._adjacency[edge.source]:
            if (
                existing.dest == edge.dest
                and existing.line == edge.line
                and existing.distance == edge.distance
            ):
                return
        self._adjacency[edge.source].append(edge)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected connection (stored as two directed edges)."""
        self._add_directed(edge)
        self._add_directed(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adj(self, node: str) -> List[Edge]:
        """Return the outgoing edges of a node (empty list if unknown)."""
        return self._adjacency.get(node, [])

    @property
    def edge_count(self) -> int:
        """Total number of directed edge records."""
        return sum(len(edges) for edges in self._adjacency.values())

    # -- station line information -------------------------------------------

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the list of lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def lines_of(self, station_name: str) -> List[str]:
        """Return the lines serving a station name (copy of the list)."""
        return list(self.station_lines.get(station_name, []))


# ---------------------------------------------------------------------------
# Query / route / summary records
# ---------------------------------------------------------------------------

@dataclass
class Query:
    """A validated passenger query."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Transfer:
    """A station where the passenger changes lines."""

    station_name: str
    involved_lines: List[str]


@dataclass
class Route:
    """The result of a path query.

    Attributes:
        station_names: Station names ordered from start to end.
        total_distance: Total distance in meters.
        transfer_count: Number of line changes.
        estimated_time: Estimated travel time in minutes.
        lines: Unique line names used, in order of first use.
        transfers: Transfer stations with their involved lines.
        segments: Consecutive same-line runs as (line, station names).
    """

    station_names: List[str]
    total_distance: int
    transfer_count: int
    estimated_time: float
    lines: List[str]
    transfers: List[Transfer]
    segments: List[Tuple[str, List[str]]]


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_meters: int
    total_fare: int
    transfer_count: int
    estimated_time: float
