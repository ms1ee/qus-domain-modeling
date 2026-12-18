"""Domain model classes for the Beijing Subway fare calculation system.

Contains the graph data structure (weighted undirected graph with adjacency
lists), the edge/segment/route/summary value objects and the query and
integrity-check result records.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional


@dataclass
class Station:
    """Descriptive record of a subway station."""

    station_id: str
    name: str
    number: int
    is_transfer_station: bool = False


@dataclass
class Line:
    """Descriptive record of a subway line."""

    name: str
    code: str = ""


@dataclass
class Connection:
    """Descriptive record of a connection between two adjacent stations."""

    distance: float
    bidirectional: bool = True


@dataclass(frozen=True)
class Edge:
    """An undirected weighted edge between two station numbers on a given line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    source: int
    dest: int
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller. The graph stores adjacency
    lists keyed by station number, plus name <-> number mappings and the
    lines serving each station (used for transfer detection).
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}

    # ------------------------------------------------------------------ nodes
    def add_station(self, name: str, number: int, lines: Optional[List[str]] = None) -> None:
        """Register a station name with its number and optionally its lines.

        Raises:
            ValueError: If the name or number is already bound to a different counterpart.
        """
        existing_number = self.station_to_number.get(name)
        if existing_number is not None and existing_number != number:
            raise ValueError(f"Station '{name}' already has number {existing_number}")
        existing_name = self.number_to_station.get(number)
        if existing_name is not None and existing_name != name:
            raise ValueError(f"Number {number} is already used by '{existing_name}'")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._adj.setdefault(number, [])
        if lines is not None:
            self.set_station_lines(name, lines)
        else:
            self.station_lines.setdefault(name, [])

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Replace the set of lines serving a station (order preserved, duplicates removed)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def rename_station(self, old_name: str, new_name: str) -> None:
        """Rename a station while keeping its number and edges."""
        number = self.station_to_number.pop(old_name)
        self.station_to_number[new_name] = number
        self.number_to_station[number] = new_name
        self.station_lines[new_name] = self.station_lines.pop(old_name, [])

    def has_node(self, number: int) -> bool:
        """Return True if the station number is present in the graph."""
        return number in self._adj

    def nodes(self) -> List[int]:
        """Return all station numbers in the graph."""
        return list(self._adj.keys())

    # ------------------------------------------------------------------ edges
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge (it is visible from both endpoints).

        Raises:
            ValueError: For self-loops or negative distances.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        if edge.distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self._adj.setdefault(edge.source, []).append(edge)
        self._adj.setdefault(edge.dest, []).append(edge)
        self._edge_count += 1

    def adjacent(self, number: int) -> List[Edge]:
        """Return the list of edges incident to a station number."""
        return self._adj.get(number, [])

    @staticmethod
    def other_end(edge: Edge, number: int) -> int:
        """Return the endpoint of an edge that is not `number`."""
        return edge.dest if edge.source == number else edge.source

    def edges(self) -> Iterator[Edge]:
        """Iterate over every distinct edge exactly once."""
        seen = set()
        for incident in self._adj.values():
            for edge in incident:
                if id(edge) in seen:
                    continue
                seen.add(id(edge))
                yield edge

    def has_edge(self, u: int, v: int, line: Optional[str] = None) -> bool:
        """Return True if an edge between u and v exists (optionally on a given line)."""
        for edge in self._adj.get(u, []):
            if self.other_end(edge, u) == v and (line is None or edge.line == line):
                return True
        return False

    def update_edge_distance(self, u: int, v: int, distance: float, line: Optional[str] = None) -> int:
        """Update the distance of every edge between u and v (optionally on one line).

        Returns:
            The number of edges updated.
        """
        if distance <= 0:
            raise ValueError("Distance must be positive")
        replacements: Dict[int, Edge] = {}
        for node in (u, v):
            incident = self._adj.get(node, [])
            for i, edge in enumerate(incident):
                if {edge.source, edge.dest} != {u, v}:
                    continue
                if line is not None and edge.line != line:
                    continue
                new_edge = replacements.get(id(edge))
                if new_edge is None:
                    new_edge = Edge(edge.source, edge.dest, distance, edge.line)
                    replacements[id(edge)] = new_edge
                incident[i] = new_edge
        return len(replacements)

    # ------------------------------------------------------------- statistics
    @property
    def node_count(self) -> int:
        """Number of stations (nodes) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    def memory_usage_mb(self) -> float:
        """Approximate memory footprint of the graph structures in megabytes."""
        total = (
            sys.getsizeof(self._adj)
            + sys.getsizeof(self.station_lines)
            + sys.getsizeof(self.station_to_number)
            + sys.getsizeof(self.number_to_station)
        )
        for incident in self._adj.values():
            total += sys.getsizeof(incident)
        for edge in self.edges():
            total += sys.getsizeof(edge)
        for name, lines in self.station_lines.items():
            total += sys.getsizeof(name) + sys.getsizeof(lines)
        return total / (1024 * 1024)


@dataclass
class Query:
    """A passenger query: start and end stations and the search settings used."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Segment:
    """A continuous ride on one line within a route."""

    line_name: str
    distance: float
    station_count: int
    stations: List[str] = field(default_factory=list)


@dataclass
class TransferInfo:
    """A transfer point where the passenger changes from one line to another."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """The computed travel route with its distance, fare and transfer information."""

    start: str
    end: str
    mode: str
    station_names: List[str]
    segments: List[Segment]
    transfers: List[TransferInfo]
    total_distance: float
    transfer_count: int
    fare: int
    estimated_time: float
    lines: List[str]


@dataclass
class Summary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class IntegrityCheckResult:
    """Outcome of a data integrity check."""

    passed: bool
    issues: List[str] = field(default_factory=list)
