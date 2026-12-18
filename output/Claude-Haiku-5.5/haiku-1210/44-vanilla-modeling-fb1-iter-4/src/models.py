"""Core data models: graph edges, the weighted undirected subway graph, and
query / route / report records used across the program."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Edge:
    """A connection between two stations (identified by station numbers).

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
    """

    source: int
    dest: int
    distance: float
    line: str

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equals distance)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller via :meth:`set_station_number`.
    Adjacency lists hold :class:`Edge` objects; each edge is stored in the
    lists of both of its endpoints, so the graph is undirected.
    """

    def __init__(self):
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.station_lines: dict[str, list[str]] = {}
        self._adj: dict[int, list[Edge]] = {}
        self._edge_count = 0

    # ------------------------------------------------------------------ nodes
    @property
    def node_count(self) -> int:
        """Number of stations (nodes) in the graph."""
        return len(self.number_to_station)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    def set_station_number(self, station_name: str, number: int) -> None:
        """Associate a station name with a numeric identifier."""
        existing = self.number_to_station.get(number)
        if existing is not None and existing != station_name:
            raise ValueError(f"Number {number} already used by '{existing}'")
        self.station_to_number[station_name] = number
        self.number_to_station[number] = station_name
        self._adj.setdefault(number, [])
        self.station_lines.setdefault(station_name, [])

    def has_station(self, station_name: str) -> bool:
        """Return True if a station with this name exists."""
        return station_name in self.station_to_number

    def number_of(self, station_name: str) -> int:
        """Return the station number for ``station_name``."""
        try:
            return self.station_to_number[station_name]
        except KeyError:
            raise KeyError(f"Unknown station '{station_name}'") from None

    def name_of(self, number: int) -> str:
        """Return the station name for ``number``."""
        try:
            return self.number_to_station[number]
        except KeyError:
            raise KeyError(f"Unknown station number {number}") from None

    def has_vertex(self, number: int) -> bool:
        """Return True if the station number is part of the graph."""
        return number in self._adj

    def vertices(self) -> list[int]:
        """Return all station numbers in ascending order."""
        return sorted(self._adj)

    # ------------------------------------------------------------ line data
    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Replace the list of lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name: str) -> list[str]:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.station_lines.get(station_name, [])) > 1

    def all_lines(self) -> list[str]:
        """Return every distinct line name present in the network, sorted."""
        lines = set()
        for values in self.station_lines.values():
            lines.update(values)
        return sorted(lines)

    # ----------------------------------------------------------------- edges
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between two stations."""
        if edge.distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self._adj.setdefault(edge.source, []).append(edge)
        if edge.dest != edge.source:
            self._adj.setdefault(edge.dest, []).append(edge)
        self._edge_count += 1

    def adjacent(self, vertex: int) -> list[Edge]:
        """Return the edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def find_edges(self, a: int, b: int, line: Optional[str] = None) -> list[Edge]:
        """Return edges between stations ``a`` and ``b`` (optionally on one line)."""
        result = []
        for edge in self._adj.get(a, []):
            if {edge.source, edge.dest} == {a, b} and (line is None or edge.line == line):
                result.append(edge)
        return result

    def update_edge_distance(self, a: int, b: int, distance: float, line: Optional[str] = None) -> int:
        """Update the distance of edges between ``a`` and ``b``.

        Returns the number of edges updated.
        """
        if distance < 0:
            raise ValueError("Distance must be non-negative")
        edges = self.find_edges(a, b, line)
        for edge in edges:
            edge.distance = float(distance)
        return len(edges)


@dataclass
class Query:
    """A user query for a path between two stations."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Transfer:
    """A transfer point where passengers change from one line to another."""

    station_name: str
    line_names: list[str] = field(default_factory=list)


@dataclass
class Route:
    """The computed route between two stations together with its summary."""

    stations: list[str]
    edges: list[Edge]
    total_distance_meters: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float
    lines: list[str] = field(default_factory=list)
    transfers: list[Transfer] = field(default_factory=list)


@dataclass
class Report:
    """A rendered report of a query result."""

    format: str
    content: str
