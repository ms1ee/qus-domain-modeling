"""
Core domain models for the Beijing Subway fare calculation system.

Contains the weighted undirected graph (``Graph``), the edge type (``Edge``)
and the query / route / report data holders used by the CLI and reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


class Edge:
    """An undirected weighted connection between two stations on one line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also used as the graph weight).
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def other(self, node: str) -> str:
        """Return the endpoint opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node!r} is not an endpoint of this edge")

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are supplied by the caller (see ``DataManager``). The graph
    also keeps the mapping from station number to station name and the list of
    lines each station serves (``station_lines``, keyed by station name).
    """

    def __init__(self) -> None:
        self._adj: dict[str, list[Edge]] = {}
        self._names: dict[str, str] = {}
        self.station_lines: dict[str, list[str]] = {}
        self._edge_count = 0

    # ----- node management -------------------------------------------------
    def add_station(self, number: str, name: str) -> None:
        """Register a station node with its number and name."""
        self._names[number] = name
        self._adj.setdefault(number, [])

    def station_name(self, number: str) -> str:
        """Return the station name for a station number."""
        return self._names[number]

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Record the lines served by a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def lines_of(self, station_name: str) -> list[str]:
        """Return the lines served by a station name (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name: str) -> bool:
        """A station is a transfer (interchange) station if it serves more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    def contains(self, number: str) -> bool:
        """True if the station number is a node of this graph."""
        return number in self._adj

    def nodes(self) -> list[str]:
        """Return all station numbers in insertion order."""
        return list(self._adj.keys())

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge (it is visible from both endpoints)."""
        for node in (edge.source, edge.dest):
            self._adj.setdefault(node, [])
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, number: str) -> list[Edge]:
        """Return the edges incident to a station number."""
        return self._adj.get(number, [])

    @property
    def node_count(self) -> int:
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        return self._edge_count


@dataclass
class Query:
    """A user query for a route between two stations."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class RouteSegment:
    """A continuous ride on a single line between two stations."""

    from_station: str
    to_station: str
    line_name: str
    distance_m: float


@dataclass
class Transfer:
    """A change of line at an interchange station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """The complete result of a route calculation."""

    query: Query
    stations: list[str] = field(default_factory=list)
    segments: list[RouteSegment] = field(default_factory=list)
    transfers: list[Transfer] = field(default_factory=list)
    total_distance_m: float = 0.0
    fare_yuan: int = 0
    transfer_count: int = 0
    estimated_time_min: float = 0.0
    involved_lines: list[str] = field(default_factory=list)


@dataclass
class Report:
    """A rendered report in a given format ('text' or 'json')."""

    format: str
    content: str
