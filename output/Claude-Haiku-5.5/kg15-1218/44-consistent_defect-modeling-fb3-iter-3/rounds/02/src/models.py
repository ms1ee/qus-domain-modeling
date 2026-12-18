"""
Core data models for the subway network: the weighted graph, edges, and the
route / summary result objects produced by path calculation.
"""

import sys
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Set, Tuple


class Edge:
    """
    A directed, weighted connection between two stations.

    Attributes:
        source: Station number of the origin of the edge.
        dest: Station number of the destination of the edge.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by the shortest-path algorithm (equal to distance in meters)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """
    Weighted graph of subway stations.

    Every added edge is traversable in its listed direction. If the reverse
    direction of an edge is not listed explicitly, a reverse edge with the same
    distance and line is added automatically, so a connection listed once can
    be travelled both ways.

    Station numbers are assigned by the caller (see ``data_loader.build_graph``);
    the graph only stores the name <-> number mapping and the adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of lines serving it.
        graph: Adjacency lists mapping station number -> list of outgoing Edge.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._listed_edges: List[Edge] = []
        self._listed_pairs: Set[Tuple[int, int]] = set()
        self._implicit: Dict[Tuple[int, int], Edge] = {}
        self._name_to_number: Dict[str, int] = {}
        self._number_to_name: Dict[int, str] = {}
        self.station_lines: Dict[str, List[str]] = {}

    @property
    def graph(self) -> Dict[int, List[Edge]]:
        """Adjacency-list dictionary (station number -> outgoing edges)."""
        return self._adjacency

    # ----- station management -------------------------------------------------
    def register_station(self, name: str, number: int) -> None:
        """
        Register a station name with its caller-assigned number.

        Raises:
            TypeError: If the number is not an integer.
            ValueError: If the name or number is already bound to another station.
        """
        if isinstance(number, bool) or not isinstance(number, int):
            raise TypeError("Station number must be an integer")
        existing = self._name_to_number.get(name)
        if existing is not None and existing != number:
            raise ValueError(f"Station '{name}' is already registered with number {existing}")
        owner = self._number_to_name.get(number)
        if owner is not None and owner != name:
            raise ValueError(f"Number {number} is already used by station '{owner}'")
        self._name_to_number[name] = number
        self._number_to_name[number] = name
        self._adjacency.setdefault(number, [])
        self.station_lines.setdefault(name, [])

    def has_station(self, name: str) -> bool:
        """Return True if a station with this name is registered."""
        return name in self._name_to_number

    def has_vertex(self, number: int) -> bool:
        """Return True if a vertex with this station number exists."""
        return number in self._adjacency

    def number_of(self, name: str) -> int:
        """Return the station number for a registered station name."""
        return self._name_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        return self._number_to_name[number]

    def station_names(self) -> List[str]:
        """Return all registered station names in registration order."""
        return list(self._name_to_number.keys())

    def station_count(self) -> int:
        """Return the number of registered stations."""
        return len(self._number_to_name)

    def vertices(self) -> List[int]:
        """Return all vertex (station) numbers."""
        return list(self._adjacency.keys())

    # ----- line management ----------------------------------------------------
    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Replace the line list of a station, removing duplicates while keeping order."""
        unique: List[str] = []
        for line in lines:
            line = str(line)
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_station_line(self, station_name: str, line: str) -> None:
        """Add a line to a station's line list if it is not already present."""
        lines = self.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    def lines_of(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def lines(self) -> List[str]:
        """Return the sorted list of all distinct line names used by edges."""
        names = {edge.line for edge in self._listed_edges}
        return sorted(names)

    # ----- edge management ----------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """
        Add an edge in its listed direction.

        If the reverse direction is not listed explicitly, a reverse edge is
        added automatically (replaced later if the reverse is listed).
        """
        source, dest = edge.source, edge.dest
        key = (source, dest)

        # A listed edge supersedes an implicit reverse edge with the same direction.
        implicit_old = self._implicit.pop(key, None)
        if implicit_old is not None:
            self._adjacency[source].remove(implicit_old)

        self._adjacency.setdefault(source, []).append(edge)
        self._adjacency.setdefault(dest, [])
        self._listed_edges.append(edge)
        self._listed_pairs.add(key)

        reverse = (dest, source)
        if reverse not in self._listed_pairs and reverse not in self._implicit:
            implicit = Edge(dest, source, edge.distance, edge.line)
            self._implicit[reverse] = implicit
            self._adjacency[dest].append(implicit)

    def adjacent(self, number: int) -> List[Edge]:
        """Return the outgoing edges of a station (empty list if unknown)."""
        return self._adjacency.get(number, [])

    def edges(self) -> Iterator[Edge]:
        """Iterate over all explicitly listed edges."""
        yield from self._listed_edges

    # ----- statistics ---------------------------------------------------------
    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations)."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of explicitly listed edges."""
        return len(self._listed_edges)

    @property
    def memory_usage_mb(self) -> float:
        """Approximate memory footprint of the adjacency structure in megabytes."""
        total = sys.getsizeof(self._adjacency)
        for edge_list in self._adjacency.values():
            total += sys.getsizeof(edge_list)
            for edge in edge_list:
                total += sys.getsizeof(edge)
        return total / (1024 * 1024)


@dataclass
class Route:
    """
    Result of a path query.

    Attributes:
        station_numbers: Station numbers in journey order (origin first).
        station_names: Station names in journey order (origin first).
        edges: Edges traversed, in journey order.
        total_distance_meters: Sum of edge distances in meters.
        transfer_count: Number of line changes along the route.
        transfer_stations: Names of stations where a line change occurs.
        lines: Distinct line names used, in order of first use.
        estimated_time_minutes: Estimated travel time in minutes.
    """

    station_numbers: List[int]
    station_names: List[str]
    edges: List[Edge]
    total_distance_meters: float
    transfer_count: int
    transfer_stations: List[str] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    estimated_time_minutes: float = 0.0


@dataclass
class PathSummary:
    """
    Key figures extracted from a route.

    Attributes:
        total_distance_meters: Total travel distance in meters.
        total_fare_yuan: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time_minutes: Estimated travel time in minutes.
    """

    total_distance_meters: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float
