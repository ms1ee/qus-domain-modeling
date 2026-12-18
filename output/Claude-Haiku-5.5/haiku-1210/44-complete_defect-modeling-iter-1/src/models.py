"""Core domain models: edges, the weighted undirected graph, routes and queries."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional


@dataclass(frozen=True)
class Edge:
    """A directed view of a connection between two stations.

    Attributes:
        source: Station number of the origin end of the edge.
        dest: Station number of the destination end of the edge.
        distance: Physical distance in meters.
        line: Name of the subway line the connection belongs to.
    """

    source: int
    dest: int
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by the shortest path algorithm (equal to distance)."""
        return float(self.distance)


class Graph:
    """Weighted undirected graph implemented with adjacency lists.

    Station numbers (vertices) are assigned by the caller. The graph also keeps
    a mapping from station names to the lines serving each station.
    """

    def __init__(self) -> None:
        self._adjacency: dict[int, list[Edge]] = {}
        self._edge_count: int = 0
        self.station_lines: dict[str, list[str]] = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex: int) -> None:
        """Ensure that a vertex exists in the graph."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self) -> list[int]:
        """Return all vertices (station numbers) in the graph."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Associate a station name with the list of lines serving it."""
        self.station_lines[station_name] = list(lines)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge (stored in both adjacency lists).

        Raises:
            ValueError: If the edge has a negative weight.
        """
        if edge.weight < 0:
            raise ValueError(
                f"Edge weight must be non-negative, got {edge.weight} "
                f"for {edge.source}->{edge.dest}"
            )
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(
                Edge(edge.dest, edge.source, edge.distance, edge.line)
            )
        self._edge_count += 1

    def adjacent(self, vertex: int) -> list[Edge]:
        """Return the list of edges leaving ``vertex``."""
        return self._adjacency.get(vertex, [])

    # ----- statistics --------------------------------------------------------
    @property
    def node_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges (connections) in the graph."""
        return self._edge_count


@dataclass
class Route:
    """The result of a path query.

    Attributes:
        station_sequence: Ordered station names from start to end.
        total_distance_meters: Total travelled distance in meters.
        transfer_count: Number of line changes along the route.
        estimated_time_minutes: Estimated travel time in minutes.
        involved_lines: Unique line names used by the route, in order.
        edges: Edges traversed, in order (one fewer than the stations).
    """

    station_sequence: list[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    involved_lines: list[str]
    edges: list[Edge] = field(default_factory=list)


@dataclass
class Query:
    """A user query and the options it was issued with."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    format: str = "text"
    output_file: Optional[str] = None
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
