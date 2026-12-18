"""Core graph and domain data models for the subway fare system."""
import sys
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Set, Tuple


class Edge:
    """A weighted, line-labelled connection between two station numbers.

    Attributes:
        source: Station number of the starting end of the connection.
        dest: Station number of the other end of the connection.
        distance: Actual inter-station distance in meters.
        line: Name of the subway line that serves this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str):
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def reversed(self) -> "Edge":
        """Return the same connection seen from the opposite end."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers are assigned by the caller (see ``network.SubwayNetwork``);
    the graph only stores them. ``station_lines`` maps station names to the
    lines that serve them, which is needed for transfer detection.
    """

    def __init__(self):
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edge_keys: Set[Tuple[int, int, str]] = set()
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of distinct undirected edges."""
        return self._edge_count

    def add_vertex(self, vertex: int) -> None:
        """Register a station number as a vertex."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def lines_of_station(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving the given station name."""
        return list(self.station_lines.get(station_name, []))

    def add_edge(self, edge: Edge) -> bool:
        """Add an undirected edge. Duplicate (pair, line) edges are ignored.

        Returns:
            True if the edge was added, False if it already existed.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in self._edge_keys:
            return False
        self._edge_keys.add(key)
        self._edge_count += 1
        self._adjacency.setdefault(edge.source, []).append(edge)
        self._adjacency.setdefault(edge.dest, []).append(edge.reversed())
        return True

    def neighbors(self, vertex: int) -> List[Edge]:
        """Return the edges leaving ``vertex`` (each oriented from ``vertex``)."""
        return self._adjacency.get(vertex, [])

    def has_edge(self, a: int, b: int) -> bool:
        """Return True if any edge joins the two vertices."""
        return any(e.dest == b for e in self._adjacency.get(a, []))

    def edges(self) -> Iterator[Edge]:
        """Iterate over each undirected edge exactly once."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                if edge.source < edge.dest:
                    yield edge

    def memory_usage_mb(self) -> float:
        """Approximate memory used by the adjacency structure in megabytes."""
        total = sys.getsizeof(self._adjacency)
        for edge_list in self._adjacency.values():
            total += sys.getsizeof(edge_list)
            for edge in edge_list:
                total += sys.getsizeof(edge)
        return total / (1024 * 1024)


@dataclass
class LineSegment:
    """A contiguous stretch of a route travelled on a single line."""

    line_name: str
    station_names: List[str]
    distance_meters: float


@dataclass
class TransferPoint:
    """A station where the route changes from one line to another."""

    station_name: str
    lines_involved: List[str]


@dataclass
class Route:
    """Result of a path query."""

    station_sequence: List[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    lines_involved: List[str] = field(default_factory=list)
    transfer_points: List[TransferPoint] = field(default_factory=list)
    segments: List[LineSegment] = field(default_factory=list)
