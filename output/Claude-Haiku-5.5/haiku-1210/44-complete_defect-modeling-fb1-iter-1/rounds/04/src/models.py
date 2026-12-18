"""Core domain models: weighted undirected graph, edges, routes and summaries."""

from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Tuple


class Edge:
    """A weighted, undirected connection between two stations served by one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("An edge cannot connect a station to itself")
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph whose vertices are integer station numbers.

    Station numbers are assigned by the caller. The graph also stores the
    line affiliations of each station, keyed by station name.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    @property
    def adjacency_list(self) -> Dict[int, List[Edge]]:
        """Shallow copy of the adjacency mapping."""
        return {vertex: list(edges) for vertex, edges in self._adjacency.items()}

    def add_vertex(self, vertex: int) -> None:
        """Ensure a vertex exists in the graph."""
        self._adjacency.setdefault(vertex, [])

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def edges(self) -> Iterator[Edge]:
        """Iterate over each undirected edge exactly once."""
        for vertex, edges in self._adjacency.items():
            for edge in edges:
                if edge.source == vertex:
                    yield edge

    def lines_of(self, station_name: str) -> List[str]:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    def transfer_station_names(self) -> List[str]:
        """Return the sorted names of all multi-line interchange stations."""
        return sorted(name for name, lines in self.station_lines.items() if len(lines) > 1)


@dataclass
class Route:
    """A computed journey from one station to another.

    Attributes:
        station_sequence: Ordered station names from start to end.
        total_distance_meters: Sum of edge distances in meters.
        transfer_count: Number of line changes along the route.
        estimated_time_minutes: Estimated travel time in minutes.
        involved_lines: Unique line names in order of first use.
        segments: List of (line name, station names travelled on that line).
        transfer_stations: List of (station name, from line, to line).
    """

    station_sequence: List[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    involved_lines: List[str]
    segments: List[Tuple[str, List[str]]] = field(default_factory=list)
    transfer_stations: List[Tuple[str, str, str]] = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a route for quick display."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float
