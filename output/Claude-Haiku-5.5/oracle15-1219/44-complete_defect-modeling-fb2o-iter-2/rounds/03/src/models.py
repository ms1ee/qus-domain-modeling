"""Core domain models of the Beijing Subway fare calculation system.

Contains the weighted graph structure, station/line descriptions, the
network container that maps station names to graph vertex numbers, and the
query/route/summary records produced by the query service.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class Edge:
    """A weighted, line-labelled connection between two stations.

    ``source`` and ``dest`` are station numbers assigned by the caller.
    ``weight`` equals the physical distance in meters.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (meters)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Each undirected connection is stored twice: once in the adjacency list of
    each endpoint, so that traversal always sees edges oriented away from the
    current vertex.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self._edge_count = 0

    def add_vertex(self, v: int) -> None:
        """Ensure that vertex ``v`` exists in the graph."""
        self._adjacency.setdefault(v, [])

    def has_vertex(self, v: int) -> bool:
        """Return True if vertex ``v`` exists."""
        return v in self._adjacency

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines a station belongs to (multiple lines = interchange)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between ``edge.source`` and ``edge.dest``."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        self._edge_count += 1

    def adj(self, v: int) -> List[Edge]:
        """Return the edges leaving vertex ``v``."""
        return self._adjacency.get(v, [])

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adjacency.keys())

    @property
    def num_vertices(self) -> int:
        """Number of vertices."""
        return len(self._adjacency)

    @property
    def num_edges(self) -> int:
        """Number of undirected edges."""
        return self._edge_count


@dataclass
class Station:
    """A station of the network."""

    station_id: int
    name: str
    is_transfer_station: bool


@dataclass
class Line:
    """A subway line."""

    name: str
    line_id: str
    is_operational: bool = True


def normalize_station_name(name: str) -> str:
    """Produce a comparison key for station names.

    Whitespace is removed, letters are case-folded, and a trailing
    "站" (Chinese for station) or "Station" suffix is ignored.
    """
    key = re.sub(r"\s+", "", name).casefold()
    if key.endswith("站"):
        key = key[:-1]
    elif key.endswith("station"):
        key = key[: -len("station")]
    return key


def make_line_id(line_name: str) -> str:
    """Derive a stable identifier from a line name, e.g. 'Line 1' -> 'line_1'."""
    return re.sub(r"[^a-z0-9]+", "_", line_name.casefold()).strip("_")


class SubwayNetwork:
    """Container for the subway network model.

    Holds station/line metadata, the ``station_to_number`` mapping, and the
    weighted ``graph``. Station numbers are assigned here, in dataset order.
    """

    def __init__(
        self,
        name: str = "Beijing Subway",
        data_source: str = "src/subway_data.json",
        version: str = "1.0",
    ) -> None:
        self.name = name
        self.data_source = data_source
        self.version = version
        self.stations: Dict[str, Station] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_name: Dict[int, str] = {}
        self.lines: Dict[str, Line] = {}
        self.line_stations: Dict[str, List[str]] = {}
        self.graph = Graph()
        self._normalized_index: Dict[str, str] = {}

    @classmethod
    def from_data(cls, data: dict) -> "SubwayNetwork":
        """Build a network from a dataset dictionary.

        Raises:
            ValueError: on duplicate stations or connections referencing unknown stations.
        """
        network = cls()
        network._load(data)
        return network

    def _register_line(self, line_name: str) -> None:
        if line_name not in self.lines:
            self.lines[line_name] = Line(line_name, make_line_id(line_name), True)
            self.line_stations[line_name] = []

    def _load(self, data: dict) -> None:
        for entry in data.get("stations", []):
            name = entry["name"]
            if name in self.stations:
                raise ValueError(f"Duplicate station name: {name}")
            lines = list(entry.get("lines", []))
            number = len(self.station_to_number)
            self.stations[name] = Station(number, name, len(lines) > 1)
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self._normalized_index.setdefault(normalize_station_name(name), name)
            self.graph.set_station_lines(name, lines)
            self.graph.add_vertex(number)
            for line_name in lines:
                self._register_line(line_name)
                self.line_stations[line_name].append(name)

        for connection in data.get("connections", []):
            source_name = connection["source"]
            dest_name = connection["dest"]
            line_name = connection["line"]
            if source_name not in self.station_to_number:
                raise ValueError(f"Connection references unknown station: {source_name}")
            if dest_name not in self.station_to_number:
                raise ValueError(f"Connection references unknown station: {dest_name}")
            self._register_line(line_name)
            self.graph.add_edge(
                Edge(
                    self.station_to_number[source_name],
                    self.station_to_number[dest_name],
                    connection["distance"],
                    line_name,
                )
            )

    def resolve_station_name(self, raw_name: str) -> Optional[str]:
        """Map user input to the official station name, or None if unknown."""
        if raw_name is None:
            return None
        candidate = raw_name.strip()
        if candidate in self.stations:
            return candidate
        return self._normalized_index.get(normalize_station_name(candidate))

    @property
    def station_count(self) -> int:
        """Number of stations in the network."""
        return len(self.stations)


@dataclass
class Query:
    """A passenger query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    timestamp: str


@dataclass
class Segment:
    """A contiguous ride on one line."""

    line: str
    start_station: str
    end_station: str
    stop_count: int
    distance_m: float


@dataclass
class TransferPoint:
    """A station where the passenger changes lines."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """A computed route."""

    station_sequence: List[str]
    segments: List[Segment]
    transfers: List[TransferPoint]
    total_distance_m: float
    transfer_count: int
    lines: List[str] = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class QueryResult:
    """Complete result of a query: input, route, and summary."""

    query: Query
    route: Route
    summary: PathSummary
