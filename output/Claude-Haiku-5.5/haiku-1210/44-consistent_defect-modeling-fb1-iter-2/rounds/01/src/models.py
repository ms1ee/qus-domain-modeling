"""Core domain models for the Beijing Subway fare calculation system.

This module contains the weighted directed graph used for path computation,
the user-facing exception hierarchy, and the lightweight data classes that
describe routes, segments, transfers and queries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Iterator, List, Optional


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class SubwayError(Exception):
    """Base class for all user-facing errors of the system."""


class InputFormatError(SubwayError):
    """Raised when a query string does not follow the expected format."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be resolved to any station."""


class PathNotFoundError(SubwayError):
    """Raised when no path exists between two stations under the constraints."""


# ---------------------------------------------------------------------------
# Graph elements
# ---------------------------------------------------------------------------

class Edge:
    """A directed, weighted connection from station ``source`` to ``dest``.

    ``source`` and ``dest`` are station numbers assigned by the caller.
    The weight of an edge is its physical distance in meters.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if distance < 0:
            raise ValueError(f"edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted directed graph of subway stations.

    Station numbers are assigned by the caller. The graph stores:
      * ``station_to_number``: station name -> station number (when registered by number)
      * ``station_lines``: station name -> list of line names serving it
      * adjacency lists: station number -> outgoing edges
    Connections are used only in the direction in which they were added.
    Stations referenced by ``set_station_lines``, ``add_station_line`` or
    ``add_edge`` are registered automatically.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._name_to_number: Dict[str, int] = {}
        self._number_to_name: Dict[int, str] = {}
        self.station_lines: Dict[str, List[str]] = {}

    # ----- station management -------------------------------------------

    @property
    def station_to_number(self) -> Dict[str, int]:
        """Mapping from station name to station number (read-only by convention)."""
        return self._name_to_number

    @property
    def station_count(self) -> int:
        """Number of known stations."""
        return len(self.station_lines)

    @property
    def edge_count(self) -> int:
        """Number of directed edges in the graph."""
        return sum(len(edges) for edges in self._adjacency.values())

    def add_station(self, name: str, number: int) -> None:
        """Register a station name with a caller-assigned number."""
        if not name:
            raise ValueError("station name must not be empty")
        if name in self._name_to_number:
            raise ValueError(f"station already exists: {name}")
        if number in self._number_to_name:
            raise ValueError(f"station number already in use: {number}")
        self._name_to_number[name] = number
        self._number_to_name[number] = name
        self._adjacency.setdefault(number, [])
        self.station_lines.setdefault(name, [])

    def has_station(self, name: str) -> bool:
        """Return True if a station with this name has a number."""
        return name in self._name_to_number

    def has_number(self, number: int) -> bool:
        """Return True if this station number is known to the graph."""
        return number in self._number_to_name or number in self._adjacency

    def number_of(self, name: str) -> int:
        """Return the number of a station, raising StationNotFoundError if unknown."""
        try:
            return self._name_to_number[name]
        except KeyError:
            raise StationNotFoundError(f"station '{name}' is not in the network") from None

    def name_of(self, number: int) -> str:
        """Return the name of a station number."""
        try:
            return self._number_to_name[number]
        except KeyError:
            raise StationNotFoundError(f"unknown station number: {number}") from None

    def stations(self) -> List[str]:
        """Return all known station names in registration order."""
        return list(self.station_lines)

    def next_number(self) -> int:
        """Return an unused station number (one greater than the current maximum)."""
        numbers = list(self._number_to_name) + list(self._adjacency)
        return max(numbers, default=-1) + 1

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Replace the list of lines serving a station (duplicates are removed)."""
        if not station_name:
            raise ValueError("station name must not be empty")
        cleaned = [line.strip() for line in lines if line and line.strip()]
        self.station_lines[station_name] = list(dict.fromkeys(cleaned))

    def add_station_line(self, station_name: str, line: str) -> None:
        """Add a line to a station's line list if it is not already present."""
        if not station_name:
            raise ValueError("station name must not be empty")
        self.station_lines.setdefault(station_name, [])
        line = line.strip()
        if line and line not in self.station_lines[station_name]:
            self.station_lines[station_name].append(line)

    def lines_of(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name: str) -> bool:
        """A station is an interchange when it is served by more than one line."""
        return len(self.lines_of(station_name)) > 1

    def lines(self) -> List[str]:
        """Return a sorted list of all distinct line names in the network."""
        result = set()
        for line_list in self.station_lines.values():
            result.update(line_list)
        return sorted(result)

    def rename_station(self, old_name: str, new_name: str) -> None:
        """Rename a station while keeping its number and edges."""
        if old_name not in self.station_lines:
            raise StationNotFoundError(f"station '{old_name}' is not in the network")
        if not new_name:
            raise ValueError("new station name must not be empty")
        if new_name != old_name and new_name in self.station_lines:
            raise ValueError(f"station already exists: {new_name}")
        lines = self.station_lines.pop(old_name)
        self.station_lines[new_name] = lines
        if old_name in self._name_to_number:
            number = self._name_to_number.pop(old_name)
            self._name_to_number[new_name] = number
            self._number_to_name[number] = new_name

    # ----- connection management ----------------------------------------

    def add_edge(self, edge: Edge) -> None:
        """Add a directed edge. Station numbers are used as given by the caller."""
        self._adjacency.setdefault(edge.source, []).append(edge)
        self._adjacency.setdefault(edge.dest, [])

    def get_edges(self, number: int) -> List[Edge]:
        """Return the outgoing edges of a station number (empty list if none)."""
        return self._adjacency.get(number, [])

    def all_edges(self) -> Iterator[Edge]:
        """Iterate over every directed edge in the graph."""
        for edges in self._adjacency.values():
            for edge in edges:
                yield edge


# ---------------------------------------------------------------------------
# Result data classes
# ---------------------------------------------------------------------------

@dataclass
class Station:
    """Descriptive station record."""

    name: str
    station_id: str
    number: int
    is_transfer_station: bool = False


@dataclass
class Line:
    """Descriptive line record."""

    name: str
    line_id: str
    station_sequence: List[str] = field(default_factory=list)


@dataclass
class Segment:
    """A contiguous part of a route travelled on a single line."""

    start_station: str
    end_station: str
    line_name: str
    distance_meters: float


@dataclass
class Transfer:
    """A line change at an interchange station."""

    station_name: str
    involved_lines: List[str]
    transfer_time_minutes: float


@dataclass
class Route:
    """A computed route between two stations."""

    station_sequence: List[str]
    edges: List[Edge]
    total_distance_meters: float
    mode: str
    max_transfers: Optional[int] = None
    line_preference: str = ""
    transfer_count: int = 0

    @property
    def lines_used(self) -> List[str]:
        """Ordered list of distinct lines used by the route."""
        result: List[str] = []
        for edge in self.edges:
            if edge.line not in result:
                result.append(edge.line)
        return result


@dataclass
class Query:
    """A user query (starting station, ending station, mode and time)."""

    start_station: str
    end_station: str
    mode: str
    timestamp: datetime = field(default_factory=datetime.now)
