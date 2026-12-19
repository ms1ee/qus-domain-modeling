"""Core graph data structures and result containers for the subway system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: number of the first station.
        dest: number of the second station.
        distance: physical distance in meters (used as the edge weight).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError(f"self-loop edges are not allowed (station {source})")
        if distance < 0:
            raise ValueError(f"edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by the shortest path algorithm (equals the distance)."""
        return self.distance

    def other_end(self, node: int) -> int:
        """Return the endpoint of this edge opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"station {node} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge({self.source}, {self.dest}, distance={self.distance}, "
                f"line={self.line!r})")


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers are assigned by the caller. The graph stores:
        adjacency: mapping station number -> list of incident Edge objects.
        station_lines: mapping station name -> list of line names serving it.
    """

    def __init__(self) -> None:
        self.adjacency: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self._edge_count = 0

    @property
    def node_count(self) -> int:
        """Number of stations (nodes) in the graph."""
        return len(self.adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    def add_node(self, number: int) -> None:
        """Register a station number as a node (no-op if already present)."""
        self.adjacency.setdefault(number, [])

    def has_node(self, number: int) -> bool:
        """Return True if the station number exists in the graph."""
        return number in self.adjacency

    def nodes(self) -> List[int]:
        """Return all station numbers in the graph."""
        return list(self.adjacency.keys())

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Record the lines serving a station, removing duplicates while keeping order."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints as nodes if needed."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def get_edges(self, number: int) -> List[Edge]:
        """Return the list of edges incident to a station number (empty if unknown)."""
        return self.adjacency.get(number, [])


@dataclass
class Route:
    """A computed travel route with its descriptive details.

    Attributes:
        station_sequence: station names in travel order (start to end).
        total_distance: total distance in meters.
        transfer_count: number of line changes along the route.
        involved_lines: distinct line names used, in order of first use.
        transfers: list of (station name, from line, to line) tuples.
        segments: list of (line, start station, end station, distance in meters).
    """

    station_sequence: List[str] = field(default_factory=list)
    total_distance: float = 0.0
    transfer_count: int = 0
    involved_lines: List[str] = field(default_factory=list)
    transfers: List[Tuple[str, str, str]] = field(default_factory=list)
    segments: List[Tuple[str, str, str, float]] = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a route.

    Attributes:
        total_distance_meters: total distance in meters.
        total_distance_km: total distance in kilometers.
        total_fare: fare in yuan.
        transfer_count: number of transfers.
        estimated_time: estimated travel time in minutes.
    """

    total_distance_meters: float
    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time: float
