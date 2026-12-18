"""Domain models for the Beijing Subway fare calculation system.

This module contains the weighted graph structure, the network model that
maps official station names to graph node numbers, and the data classes
describing queries, routes, segments and transfers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional


class Edge:
    """An undirected weighted connection between two station nodes.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight, equal to the distance in meters."""
        return self.distance

    def other_end(self, station: int) -> int:
        """Return the endpoint opposite to ``station``.

        Raises:
            ValueError: If ``station`` is not an endpoint of this edge.
        """
        if station == self.source:
            return self.dest
        if station == self.dest:
            return self.source
        raise ValueError(f"Station {station} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as an adjacency list.

    Station numbers are assigned by the caller; the graph only manages nodes
    and edges. ``station_lines`` maps official station names to the lines
    that serve them. A station served by more than one line is a transfer
    station.
    """

    def __init__(self) -> None:
        self.adjacency_list: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self._edge_count = 0

    @property
    def station_count(self) -> int:
        """Number of station nodes in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges added to the graph."""
        return self._edge_count

    def add_station(self, number: int) -> None:
        """Ensure a node with the given station number exists."""
        self.adjacency_list.setdefault(number, [])

    def has_station(self, number: int) -> bool:
        """Return True if a node with the given number exists."""
        return number in self.adjacency_list

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Replace the list of lines serving a station (duplicates removed)."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_station_line(self, station_name: str, line: str) -> None:
        """Add a single line to the lines serving a station, if not already present."""
        lines = self.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints as nodes."""
        self.add_station(edge.source)
        self.add_station(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent_edges(self, number: int) -> List[Edge]:
        """Return the edges incident to the given station number."""
        return self.adjacency_list.get(number, [])


@dataclass
class Station:
    """A subway station identified by its graph number and official name."""

    id: int
    name: str
    lines: List[str] = field(default_factory=list)

    @property
    def is_transfer_station(self) -> bool:
        """True if the station is served by more than one line."""
        return len(self.lines) > 1


@dataclass
class Line:
    """A subway line with the ordered list of stations it serves."""

    name: str
    station_sequence: List[str] = field(default_factory=list)

    def add_station(self, station_name: str) -> None:
        """Append a station to the line if it is not already part of it."""
        if station_name not in self.station_sequence:
            self.station_sequence.append(station_name)


@dataclass
class Query:
    """A user fare/route query."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class RouteSegment:
    """A contiguous run of stations travelled on a single line."""

    start_station: str
    end_station: str
    distance_meters: float
    line: str


@dataclass
class Transfer:
    """A line change occurring at a station along a route."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """The computed result of a route query."""

    station_sequence: List[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    fare_yuan: int
    segments: List[RouteSegment] = field(default_factory=list)
    transfers: List[Transfer] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)


class SubwayNetwork:
    """The Beijing Subway network: graph plus name/number mappings and lines."""

    def __init__(self) -> None:
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.lines: Dict[str, Line] = {}

    @classmethod
    def from_data(cls, data: dict) -> "SubwayNetwork":
        """Build a network from the dataset dictionary."""
        network = cls()
        for entry in data.get("stations", []):
            network.add_station(entry["name"], entry.get("lines", []))
        for conn in data.get("connections", []):
            network.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
        return network

    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Register a station (if new) and merge in the given lines.

        Returns:
            The station number assigned to the station.
        """
        number = self.station_to_number.get(name)
        if number is None:
            number = len(self.station_to_number) + 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_station(number)
        for line in lines:
            self.graph.add_station_line(name, line)
        return number

    def add_connection(self, source: str, dest: str, distance: float, line: str) -> None:
        """Add a connection between two stations operated by ``line``."""
        if distance <= 0:
            raise ValueError(f"Connection distance must be positive, got {distance}")
        source_no = self.add_station(source, [line])
        dest_no = self.add_station(dest, [line])
        self.graph.add_edge(Edge(source_no, dest_no, distance, line))
        line_obj = self.lines.setdefault(line, Line(name=line))
        line_obj.add_station(source)
        line_obj.add_station(dest)

    def has_station(self, name: str) -> bool:
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def get_number(self, name: str) -> int:
        """Return the graph number for an official station name.

        Raises:
            ValueError: If the station does not exist.
        """
        try:
            return self.station_to_number[name]
        except KeyError:
            raise ValueError(f"Unknown station '{name}'") from None

    def station_name(self, number: int) -> str:
        """Return the official station name for a graph number."""
        return self.number_to_station[number]

    def get_station(self, name: str) -> Station:
        """Return a Station object describing the named station."""
        number = self.get_number(name)
        return Station(id=number, name=name, lines=list(self.graph.station_lines.get(name, [])))

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the named station is a multi-line interchange."""
        return len(self.graph.station_lines.get(name, [])) > 1

    def line_names(self) -> List[str]:
        """Return the sorted list of all line names in the network."""
        return sorted(self.lines)

    def station_names(self) -> List[str]:
        """Return all official station names in registration order."""
        return list(self.station_to_number)

    def resolve_name(self, name: Optional[str]) -> Optional[str]:
        """Map user input to an official station name.

        Matching is tried in order: exact name, name with/without the
        Chinese suffix "站", and case-insensitive match.

        Returns:
            The official station name, or None if no unique match exists.
        """
        if name is None:
            return None
        cleaned = name.strip()
        if not cleaned:
            return None
        candidates = [cleaned]
        if cleaned.endswith("站"):
            candidates.append(cleaned[:-1])
        else:
            candidates.append(cleaned + "站")
        for candidate in candidates:
            if candidate in self.station_to_number:
                return candidate
        lowered = cleaned.casefold()
        matches = [n for n in self.station_to_number if n.casefold() == lowered]
        return matches[0] if len(matches) == 1 else None
