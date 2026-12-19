"""Core domain models for the Beijing Subway fare system.

Contains the weighted undirected graph, the subway network container
(which assigns station numbers and supports data updates), and the
dataclasses describing queries, routes, transfers and segments.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional


class SubwayDataError(ValueError):
    """Raised when subway data is inconsistent or invalid."""


def _check_distance(distance: Any) -> float:
    """Validate a distance in meters and return it as a float.

    Raises:
        SubwayDataError: if the distance is not a finite positive number.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise SubwayDataError(f"distance must be numeric, got {distance!r}")
    if not math.isfinite(distance) or distance <= 0:
        raise SubwayDataError(f"distance must be positive, got {distance!r}")
    return float(distance)


class Edge:
    """A weighted, line-labelled connection between two stations.

    ``source`` and ``dest`` are station numbers. ``weight`` equals the
    physical distance in meters.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: str, dest: str, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = _check_distance(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (meters)."""
        return self.distance

    def other(self, vertex: str) -> str:
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph whose vertices are station numbers.

    Station numbers are assigned by the caller (see ``SubwayNetwork``).
    Each undirected edge is stored as two directed copies in the adjacency
    lists so that traversal from either endpoint is a single lookup.
    """

    def __init__(self) -> None:
        self._adj: Dict[str, List[Edge]] = {}
        # station name -> list of line names serving the station
        self.station_lines: Dict[str, List[str]] = {}
        # number of undirected edges added
        self.edge_count: int = 0

    @property
    def vertex_count(self) -> int:
        """Number of vertices in the graph."""
        return len(self._adj)

    def add_vertex(self, vertex: str) -> None:
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: str) -> bool:
        """Return True if the vertex exists."""
        return vertex in self._adj

    def vertices(self) -> List[str]:
        """Return all vertex identifiers."""
        return list(self._adj.keys())

    def adj(self, vertex: str) -> List[Edge]:
        """Return the outgoing edges of ``vertex`` (empty list if unknown)."""
        return self._adj.get(vertex, [])

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between ``edge.source`` and ``edge.dest``."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self.edge_count += 1

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Store the list of lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def set_edge_distance(self, a: str, b: str, distance: float) -> int:
        """Update the distance of all edges between vertices ``a`` and ``b``.

        Returns:
            The number of parallel edges that were updated (0 if none exist).
        """
        value = _check_distance(distance)
        updated = 0
        for edge in self._adj.get(a, []):
            if edge.dest == b:
                edge.distance = value
                updated += 1
        for edge in self._adj.get(b, []):
            if edge.dest == a:
                edge.distance = value
        return updated


def _slugify(name: str) -> str:
    """Build a simple identifier from a line name, e.g. 'Line 1' -> 'line_1'."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _normalize_name(name: str) -> str:
    """Normalize a station name for lenient matching (case and spaces ignored)."""
    return re.sub(r"\s+", "", name).lower()


@dataclass
class Line:
    """A subway line."""

    name: str
    line_id: str
    is_operating: bool = True


@dataclass
class Connection:
    """A direct connection between two adjacent stations on one line."""

    source: str
    dest: str
    distance: float
    line: str


@dataclass
class Query:
    """A user query describing a path request."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: List[str] = field(default_factory=list)


@dataclass
class Transfer:
    """A transfer (line change) occurring at a station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class RouteSegment:
    """A contiguous stretch of a route travelled on a single line."""

    from_station: str
    to_station: str
    distance_meters: float
    line: str


@dataclass
class Route:
    """The result of a path computation."""

    station_sequence: List[str]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    segments: List[RouteSegment] = field(default_factory=list)
    transfers: List[Transfer] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)


class SubwayNetwork:
    """Container for the Beijing Subway network.

    Responsibilities:
      * assign station numbers and keep name/number mappings,
      * own the ``Graph`` built from station and connection data,
      * track lines and raw connection records,
      * provide data update operations (add line, modify station, update distance).
    """

    def __init__(self, name: str = "Beijing Subway",
                 data_source: str = "subway_data.json", version: str = "1.0") -> None:
        self.name = name
        self.data_source = data_source
        self.version = version
        self.graph = Graph()
        self.lines: Dict[str, Line] = {}
        self.connections: List[Connection] = []
        self.station_to_number: Dict[str, str] = {}
        self.number_to_station: Dict[str, str] = {}
        self._next_number = 1

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @classmethod
    def from_data(cls, data: Dict[str, Any]) -> "SubwayNetwork":
        """Build a network from the dictionary loaded from ``subway_data.json``."""
        network = cls()
        for station in data.get("stations", []):
            network.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            network.add_connection(conn["source"], conn["dest"], conn["distance"],
                                   conn["line"], create_missing=True)
        return network

    # ------------------------------------------------------------------
    # Station management
    # ------------------------------------------------------------------
    def add_station(self, name: str, lines: Iterable[str] = ()) -> str:
        """Add a station (or merge lines into an existing one).

        Returns:
            The station number assigned to the station.
        """
        name = (name or "").strip()
        if not name:
            raise SubwayDataError("station name must not be empty")

        number = self.station_to_number.get(name)
        if number is None:
            number = f"S{self._next_number:04d}"
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)

        merged = self.graph.get_station_lines(name)
        for line in lines:
            line = line.strip()
            if line and line not in merged:
                merged.append(line)
            if line:
                self._register_line(line)
        self.graph.set_station_lines(name, merged)
        return number

    def modify_station(self, name: str, lines: Iterable[str]) -> None:
        """Replace the list of lines serving an existing station."""
        name = self.resolve_station(name) or name
        if not self.has_station(name):
            raise KeyError(f"unknown station {name!r}")
        cleaned: List[str] = []
        for line in lines:
            line = line.strip()
            if line and line not in cleaned:
                cleaned.append(line)
                self._register_line(line)
        self.graph.set_station_lines(name, cleaned)

    def has_station(self, name: str) -> bool:
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def resolve_station(self, text: str) -> Optional[str]:
        """Map user text to an official station name.

        Exact matches are preferred; otherwise a case- and whitespace-insensitive
        match is attempted. Returns None if no unique match exists.
        """
        text = (text or "").strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        key = _normalize_name(text)
        matches = [name for name in self.station_to_number if _normalize_name(name) == key]
        return matches[0] if len(matches) == 1 else None

    def station_number(self, name: str) -> str:
        """Return the number of a station name. Raises KeyError if unknown."""
        return self.station_to_number[name]

    def station_name(self, number: str) -> str:
        """Return the name of a station number. Raises KeyError if unknown."""
        return self.number_to_station[number]

    def station_names(self) -> List[str]:
        """Return all station names, sorted alphabetically."""
        return sorted(self.station_to_number.keys())

    def station_lines(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the names of stations served by ``line``."""
        return [name for name in self.station_names() if line in self.station_lines(name)]

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.station_lines(name)) > 1

    # ------------------------------------------------------------------
    # Line and connection management
    # ------------------------------------------------------------------
    def line_names(self) -> List[str]:
        """Return all known line names, sorted."""
        return sorted(self.lines.keys())

    def _register_line(self, name: str) -> None:
        """Ensure a line object exists for ``name``."""
        if name not in self.lines:
            self.lines[name] = Line(name=name, line_id=_slugify(name))

    def add_connection(self, source: str, dest: str, distance: float, line: str,
                       create_missing: bool = False) -> None:
        """Add a direct connection between two stations on ``line``.

        Args:
            source: name of the first station.
            dest: name of the second station.
            distance: distance in meters (must be positive).
            line: line name serving the connection.
            create_missing: if True, unknown stations are created and assigned ``line``.

        Raises:
            KeyError: if a station is unknown and ``create_missing`` is False.
            SubwayDataError: if the data is invalid.
        """
        source = (source or "").strip()
        dest = (dest or "").strip()
        line = (line or "").strip()
        if not line:
            raise SubwayDataError("connection line must not be empty")
        if source == dest:
            raise SubwayDataError(f"connection endpoints must differ: {source!r}")
        for name in (source, dest):
            if not self.has_station(name):
                if not create_missing:
                    raise KeyError(f"unknown station {name!r}")
                self.add_station(name, [line])

        value = _check_distance(distance)
        self.graph.add_edge(Edge(self.station_number(source), self.station_number(dest),
                                 value, line))
        self.connections.append(Connection(source, dest, value, line))
        self._register_line(line)

    def add_line(self, name: str, stations: List[str], distances: List[float]) -> None:
        """Add a new line from an ordered list of stations and segment distances.

        Args:
            name: new line name.
            stations: ordered station names on the line (at least two).
            distances: distances in meters between consecutive stations.
        """
        name = (name or "").strip()
        if not name:
            raise SubwayDataError("line name must not be empty")
        if any(conn.line == name for conn in self.connections):
            raise SubwayDataError(f"line {name!r} already exists")
        if len(stations) < 2:
            raise SubwayDataError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise SubwayDataError("number of distances must be one less than stations")
        for distance in distances:
            _check_distance(distance)

        self._register_line(name)
        for station in stations:
            self.add_station(station, [name])
        for index, distance in enumerate(distances):
            self.add_connection(stations[index], stations[index + 1], distance, name)

    def update_distance(self, a: str, b: str, distance: float) -> bool:
        """Update the distance between two directly connected stations.

        Returns:
            True when the distance was updated.

        Raises:
            KeyError: if the stations are unknown or not directly connected.
        """
        a_name = self.resolve_station(a) or a
        b_name = self.resolve_station(b) or b
        if not self.has_station(a_name) or not self.has_station(b_name):
            raise KeyError(f"unknown station in {a!r} / {b!r}")
        value = _check_distance(distance)
        updated = self.graph.set_edge_distance(self.station_number(a_name),
                                               self.station_number(b_name), value)
        if updated == 0:
            raise KeyError(f"no connection between {a_name!r} and {b_name!r}")
        for conn in self.connections:
            if {conn.source, conn.dest} == {a_name, b_name}:
                conn.distance = value
        return True
