"""Core domain models for the Beijing Subway network.

Contains the weighted undirected graph (``Graph``), its edges (``Edge``) and
the result objects produced by path planning (``Station``, ``Transfer``,
``Path``).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


class Edge:
    """An undirected connection between two stations.

    ``source`` and ``dest`` are station numbers. ``distance`` is in meters and
    is also exposed as ``weight`` for the shortest-path algorithm. ``line`` is
    the name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (meters)."""
        return float(self.distance)

    def reversed(self) -> "Edge":
        """Return the same connection seen from the opposite end."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are normally assigned by the caller (see ``DataManager``).
    Nodes that appear in an edge but were not registered explicitly are created
    automatically, so a graph can also be built from edges alone.
    """

    def __init__(self) -> None:
        # station number -> outgoing edges (each edge's ``source`` is the key)
        self.adjacency: Dict[int, List[Edge]] = {}
        # station name -> list of subway line names serving the station
        self.station_lines: Dict[str, List[str]] = {}
        # station name <-> station number mappings
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        # original undirected edges, one entry per connection
        self._edges: List[Edge] = []

    def register_station(self, station_name: str, number: int) -> None:
        """Register a station name under a caller-assigned number.

        Raises:
            ValueError: if the name or number is already bound to something else.
        """
        existing_number = self.station_to_number.get(station_name)
        if existing_number is not None and existing_number != number:
            raise ValueError(f"station '{station_name}' already registered")
        existing_name = self.number_to_station.get(number)
        if existing_name is not None and existing_name != station_name:
            raise ValueError(f"station number {number} already in use")
        self.station_to_number[station_name] = number
        self.number_to_station[number] = station_name
        self.adjacency.setdefault(number, [])
        self.station_lines.setdefault(station_name, [])

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the list of subway lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_node(self, number: int) -> None:
        """Ensure a node exists in the graph."""
        self.adjacency.setdefault(number, [])

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge. Unknown endpoints are created automatically.

        Raises:
            ValueError: for self-loops or negative distances.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        if edge.distance < 0:
            raise ValueError("edge distance must not be negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge.reversed())
        self._edges.append(edge)

    def neighbors(self, number: int) -> List[Edge]:
        """Return the outgoing edges of a station (empty list if unknown)."""
        return list(self.adjacency.get(number, []))

    def has_station(self, number: int) -> bool:
        return number in self.adjacency

    def station_numbers(self) -> List[int]:
        return sorted(self.adjacency)

    def edges(self) -> List[Edge]:
        """Return the undirected edges (one per connection)."""
        return list(self._edges)

    @property
    def station_count(self) -> int:
        return len(self.adjacency)

    @property
    def edge_count(self) -> int:
        return len(self._edges)


@dataclass
class Station:
    """A station appearing on a planned path."""

    name: str
    id: str
    is_transfer: bool = False


@dataclass
class Transfer:
    """A transfer (line change) at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Line:
    """A subway line with its ordered station names."""

    name: str
    id: str
    station_sequence: List[str] = field(default_factory=list)


@dataclass
class Path:
    """A fully computed trip with its summary information."""

    stations: List[Station]
    total_distance: float
    transfer_count: int
    involved_lines: List[str]
    estimated_time: float
    fare: int = 0
    transfers: List[Transfer] = field(default_factory=list)
    # ordered (line name, station names) riding segments
    segments: List[Tuple[str, List[str]]] = field(default_factory=list)

    @property
    def station_names(self) -> List[str]:
        return [station.name for station in self.stations]
