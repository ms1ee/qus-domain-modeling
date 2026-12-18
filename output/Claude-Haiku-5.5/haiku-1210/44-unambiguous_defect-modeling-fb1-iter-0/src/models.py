"""Core domain models: edges, the weighted undirected graph, stations, paths and queries."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional


class Edge:
    """A weighted connection between two stations on a subway line.

    Attributes:
        source: Station number at the starting end of the edge.
        dest: Station number at the far end of the edge.
        distance: Real distance between the stations in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("Edge distance must be a number")
        if not math.isfinite(distance) or distance < 0:
            raise ValueError(f"Edge distance must be a finite non-negative number, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return float(self.distance)

    def reversed(self) -> "Edge":
        """Return the same connection seen from the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance} m, line={self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are integers assigned by the caller. Each undirected edge is
    stored once in each endpoint's adjacency list.

    Attributes:
        adjacency_list: Mapping from station number to the list of outgoing edges.
        station_lines: Mapping from station name to the list of lines serving it.
    """

    def __init__(self) -> None:
        self.adjacency_list: dict[int, list[Edge]] = {}
        self.station_lines: dict[str, list[str]] = {}

    @property
    def node_count(self) -> int:
        """Number of station nodes in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return sum(len(edges) for edges in self.adjacency_list.values()) // 2

    def add_node(self, node_id: int) -> None:
        """Add a station node if it does not exist yet."""
        self.adjacency_list.setdefault(node_id, [])

    def has_node(self, node_id: int) -> bool:
        """Return True if the station number exists in the graph."""
        return node_id in self.adjacency_list

    def nodes(self) -> list[int]:
        """Return all station numbers in the graph."""
        return list(self.adjacency_list.keys())

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating missing endpoint nodes.

        Raises:
            ValueError: If the edge connects a station to itself.
        """
        if edge.source == edge.dest:
            raise ValueError(f"Self-loop edges are not allowed: station {edge.source}")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge.reversed())

    def adjacent(self, node_id: int) -> list[Edge]:
        """Return the outgoing edges of a station (empty list if unknown)."""
        return self.adjacency_list.get(node_id, [])

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Record the lines serving a station, keyed by station name."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> list[str]:
        """Return a copy of the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))


@dataclass
class Line:
    """A subway line."""

    line_id: str
    name: str


@dataclass
class Station:
    """A subway station as it appears in a computed path."""

    station_id: int
    name: str
    is_transfer_station: bool = False
    lines: list[str] = field(default_factory=list)


@dataclass
class PathSegment:
    """A maximal run of consecutive stops travelled on the same line."""

    line: str
    stations: list[str]
    distance: float

    @property
    def start_station(self) -> str:
        return self.stations[0]

    @property
    def end_station(self) -> str:
        return self.stations[-1]


@dataclass
class TransferInfo:
    """A transfer point where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Path:
    """A fully evaluated travel route with summary information."""

    station_sequence: list[Station]
    total_distance: float
    transfer_count: int
    estimated_time: float
    fare: int
    segments: list[PathSegment] = field(default_factory=list)
    transfers: list[TransferInfo] = field(default_factory=list)

    @property
    def total_distance_km(self) -> float:
        """Total distance converted from meters to kilometers."""
        return self.total_distance / 1000.0

    @property
    def involved_lines(self) -> list[str]:
        """Unique line names in order of first use along the route."""
        result: list[str] = []
        for segment in self.segments:
            if segment.line not in result:
                result.append(segment.line)
        return result


@dataclass
class Query:
    """A passenger query submitted through the command-line interface."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
    output_format: str = "text"
    output_file: Optional[str] = None
