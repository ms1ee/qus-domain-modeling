"""Graph data model for the Beijing Subway network.

The network is a weighted undirected graph:
  * vertices are stations, identified by integer numbers assigned by the caller;
  * edges are track segments between two adjacent stations, served by one line,
    weighted by their distance in meters.
"""

from __future__ import annotations

from typing import Dict, Iterator, List


class Edge:
    """An undirected track segment between two adjacent stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Track distance in meters (also exposed as ``weight``).
        line: Name of the subway line serving this segment.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError(f"Edge cannot connect a station to itself (station {source})")
        if distance <= 0:
            raise ValueError(f"Edge distance must be positive, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path computation (the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge that is opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Station {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge({self.source}, {self.dest}, distance={self.distance}, "
                f"line={self.line!r})")


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller (for example the DataManager);
    the graph only stores the mappings and the adjacency lists.

    Attributes:
        station_to_number: Mapping station name -> station number.
        number_to_station: Mapping station number -> station name.
        station_lines: Mapping station name -> list of line names serving it.
        adjacency: Mapping station number -> list of incident Edge objects.
    """

    def __init__(self) -> None:
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self.adjacency: Dict[int, List[Edge]] = {}
        self._edge_count: int = 0

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def vertex_count(self) -> int:
        """Number of stations (vertices) in the graph."""
        return len(self.station_to_number)

    @property
    def edge_count(self) -> int:
        """Number of track segments (undirected edges) in the graph."""
        return self._edge_count

    # ------------------------------------------------------------------
    # Station management
    # ------------------------------------------------------------------
    def add_station(self, name: str, number: int) -> None:
        """Register a station with a caller-assigned number.

        Adding the same name with the same number again is a no-op.

        Raises:
            ValueError: If the name or number is already used by a different station.
        """
        if isinstance(number, bool) or not isinstance(number, int):
            raise TypeError("Station number must be an int")
        existing = self.station_to_number.get(name)
        if existing is not None:
            if existing == number:
                return
            raise ValueError(f"Station '{name}' already registered with number {existing}")
        if number in self.number_to_station:
            raise ValueError(f"Station number {number} already used by "
                             f"'{self.number_to_station[number]}'")
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.adjacency.setdefault(number, [])
        self.station_lines.setdefault(name, [])

    def has_station(self, name: str) -> bool:
        """Return True if a station with this name is registered."""
        return name in self.station_to_number

    def number_of(self, name: str) -> int:
        """Return the station number for ``name``.

        Raises:
            KeyError: If the station is unknown.
        """
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the station name for ``number``.

        Raises:
            KeyError: If the station number is unknown.
        """
        return self.number_to_station[number]

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the list of lines serving a station (duplicates removed, order kept)."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def stations(self) -> List[str]:
        """Return all station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge to the adjacency lists of both endpoints.

        Raises:
            ValueError: If either endpoint is not a registered station.
        """
        for endpoint in (edge.source, edge.dest):
            if endpoint not in self.number_to_station:
                raise ValueError(f"Edge endpoint {endpoint} is not a registered station")
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def neighbors(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex`` (empty list if none)."""
        return self.adjacency.get(vertex, [])

    def iter_edges(self) -> Iterator[Edge]:
        """Iterate over every undirected edge exactly once."""
        for vertex, edges in self.adjacency.items():
            for edge in edges:
                if edge.source == vertex:
                    yield edge

    def all_lines(self) -> List[str]:
        """Return the sorted list of distinct line names present in the edges."""
        return sorted({edge.line for edge in self.iter_edges()})
