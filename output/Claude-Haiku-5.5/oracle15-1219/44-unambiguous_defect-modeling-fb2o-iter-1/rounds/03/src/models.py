"""Core domain models for the Beijing Subway fare calculation system.

This module contains the graph model (``Graph`` and ``Edge``), the path and
transfer result models, the query model and line-name normalisation helpers.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# Mapping between canonical English line names and their Chinese aliases.
_NAMED_LINES: Dict[str, str] = {
    "Changping Line": "昌平线",
    "Yizhuang Line": "亦庄线",
    "Fangshan Line": "房山线",
    "Airport Line": "机场线",
}


def normalize_line(name: Optional[str]) -> str:
    """Return the canonical English name of a subway line.

    Examples: ``"line 1"`` -> ``"Line 1"``, ``"1号线"`` -> ``"Line 1"``,
    ``"昌平线"`` -> ``"Changping Line"``. Unknown names are returned stripped.
    """
    if name is None:
        return ""
    text = unicodedata.normalize("NFKC", str(name)).strip()
    match = re.fullmatch(r"(?i)line\s*(\d+)", text)
    if match:
        return f"Line {int(match.group(1))}"
    match = re.fullmatch(r"(\d+)\s*号线", text)
    if match:
        return f"Line {int(match.group(1))}"
    lowered = text.lower()
    for english, chinese in _NAMED_LINES.items():
        if lowered == english.lower() or text.replace(" ", "") == chinese:
            return english
    return text


@dataclass
class Station:
    """A subway station with its registry number and transfer status."""

    name: str
    station_number: str
    is_transfer_station: bool = False


@dataclass
class Line:
    """A subway line identified by name and optional code."""

    name: str
    code: str = ""


@dataclass(eq=False)
class Edge:
    """A weighted, undirected connection between two adjacent stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Distance in meters between the two stations.
        line: Name of the line that operates this connection.
    """

    source: str
    dest: str
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    @weight.setter
    def weight(self, value: float) -> None:
        self.distance = value

    def other(self, node: str) -> str:
        """Return the endpoint of this edge that is not ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node!r} is not an endpoint of this edge")


class Graph:
    """Weighted undirected graph of subway stations.

    Nodes are station numbers (assigned by the caller). The graph also keeps a
    mapping from station names to the lines serving them.

    Attributes:
        station_lines: Dictionary mapping station name to list of line names.
    """

    def __init__(self) -> None:
        self._adj: Dict[str, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    @property
    def node_count(self) -> int:
        """Number of nodes (stations) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return len(self._edges)

    def add_node(self, number: str) -> None:
        """Register a node if it is not already present."""
        self._adj.setdefault(number, [])

    def has_node(self, number: str) -> bool:
        """Return True if the node exists."""
        return number in self._adj

    def nodes(self) -> List[str]:
        """Return all node identifiers."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the lines serving a station, removing duplicates while keeping order."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def rename_station(self, old_name: str, new_name: str) -> None:
        """Move line information from one station name to another."""
        if old_name in self.station_lines:
            self.station_lines[new_name] = self.station_lines.pop(old_name)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering its endpoints as nodes."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, number: str) -> List[Edge]:
        """Return a copy of the list of edges incident to ``number``."""
        return list(self._adj.get(number, []))

    def edges(self) -> List[Edge]:
        """Return all undirected edges once each."""
        return list(self._edges)

    def find_edges(self, u: str, v: str, line: Optional[str] = None) -> List[Edge]:
        """Return edges between ``u`` and ``v``, optionally restricted to ``line``."""
        result = []
        for edge in self._adj.get(u, []):
            if edge.other(u) != v:
                continue
            if line is None or edge.line == line:
                result.append(edge)
        return result


@dataclass
class Transfer:
    """A line change at an interchange station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Path:
    """Result of a route calculation.

    Attributes:
        station_sequence: Station names from start to end.
        segments: List of (line name, station names travelled on that line).
        total_distance_meters: Total travelled distance in meters.
        total_fare: Fare in yuan.
        transfer_count: Number of line changes.
        estimated_time_minutes: Estimated travel time in minutes.
        transfers: Details of each transfer.
        lines: Unique line names used, in travel order.
    """

    station_sequence: List[str]
    segments: List[Tuple[str, List[str]]]
    total_distance_meters: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float
    transfers: List[Transfer] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)


@dataclass
class RouteQuery:
    """A user query for a route between two stations."""

    start_station: str
    end_station: str
    mode: str = "comprehensive"
    max_transfers: Optional[int] = None
    line_preference: List[str] = field(default_factory=list)
