"""Domain models for the Beijing Subway fare calculation system."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class Edge:
    """An undirected weighted connection between two adjacent stations on one line.

    ``source`` and ``dest`` are station numbers. ``weight`` equals the distance in meters.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("an edge cannot connect a station to itself")
        distance = float(distance)
        if distance < 0:
            raise ValueError("edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path computation (distance in meters)."""
        return self.distance

    def other_end(self, node: str) -> str:
        """Return the endpoint opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"station {node!r} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Nodes are station numbers (assigned by the caller). ``station_lines`` maps
    station names to the lines serving them.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[str, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}

    def add_node(self, number: str) -> None:
        """Add a station node if it does not already exist."""
        self._adjacency.setdefault(number, [])

    def has_node(self, number: str) -> bool:
        """Return True if the station number is a node of the graph."""
        return number in self._adjacency

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines that serve a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints as nodes."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)

    def adjacent_edges(self, number: str) -> List[Edge]:
        """Return the edges incident to a station number."""
        return self._adjacency.get(number, [])

    def remove_edges_between(self, a: str, b: str, line: Optional[str] = None) -> int:
        """Remove edges between two stations (optionally only those on ``line``).

        Returns the number of removed edges.
        """
        def matches(edge: Edge) -> bool:
            pair = (edge.source == a and edge.dest == b) or (edge.source == b and edge.dest == a)
            return pair and (line is None or edge.line == line)

        targets = [edge for edge in self._adjacency.get(a, []) if matches(edge)]
        for edge in targets:
            self._adjacency[edge.source].remove(edge)
            self._adjacency[edge.dest].remove(edge)
        return len(targets)

    def nodes(self) -> List[str]:
        """Return all station numbers."""
        return list(self._adjacency)

    def all_edges(self) -> List[Edge]:
        """Return every distinct edge exactly once."""
        seen = set()
        result: List[Edge] = []
        for edges in self._adjacency.values():
            for edge in edges:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    @property
    def station_count(self) -> int:
        """Number of stations (nodes)."""
        return len(self._adjacency)

    @property
    def connection_count(self) -> int:
        """Number of connections (edges)."""
        return len(self.all_edges())

    def memory_usage_mb(self) -> float:
        """Estimate the memory footprint of the graph structure in megabytes."""
        total = sys.getsizeof(self._adjacency)
        for key, edges in self._adjacency.items():
            total += sys.getsizeof(key) + sys.getsizeof(edges)
        for edge in self.all_edges():
            total += sys.getsizeof(edge) + sys.getsizeof(edge.distance) + sys.getsizeof(edge.line)
        return total / (1024 * 1024)


@dataclass
class Station:
    """A subway station."""

    name: str
    number: str
    is_transfer_station: bool = False


@dataclass
class Line:
    """A subway line."""

    name: str
    code: str = ""


@dataclass
class Connection:
    """A connection between two adjacent stations on a line."""

    source: str
    dest: str
    distance_meters: float
    line_name: str


@dataclass
class TransferInfo:
    """A transfer point along a route."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteSegment:
    """A continuous ride on a single line."""

    line: str
    stations: List[str]


@dataclass
class Route:
    """Result of a path query."""

    station_sequence: List[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    fare_yuan: int
    lines_used: List[str] = field(default_factory=list)
    transfers: List[TransferInfo] = field(default_factory=list)
    segments: List[RouteSegment] = field(default_factory=list)

    @property
    def total_distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.total_distance_meters / 1000.0

    @property
    def transfer_stations(self) -> List[str]:
        """Names of stations where the passenger changes line."""
        return [transfer.station for transfer in self.transfers]


@dataclass
class Query:
    """A user query submitted through the CLI."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class FareRule:
    """Fare for a distance band (kilometers)."""

    min_km: float
    max_km: float
    fare_yuan: int
