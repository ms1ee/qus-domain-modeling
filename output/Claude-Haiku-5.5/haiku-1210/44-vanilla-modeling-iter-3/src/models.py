"""Core domain models for the Beijing Subway fare system.

Provides the weighted undirected graph (``Edge`` / ``Graph``), dataclasses
describing stations, lines, routes and summaries, and ``SubwayNetwork``,
which maps official station names to graph vertex numbers and supports
data maintenance (adding lines, modifying stations, updating distances).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator, Optional


def normalize_name(name: str) -> str:
    """Return a canonical comparison key for a station or line name.

    Removes all whitespace, lowercases the text and strips a trailing
    Chinese "站" (station) suffix so that "西直门站" and "西直门" match.
    """
    text = "".join(str(name).split()).lower()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class Edge:
    """An undirected weighted edge between two station vertices.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the weight).
        line: Name of the subway line this connection belongs to.
    """

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Vertices are station numbers assigned by the caller. The graph also
    keeps a ``station_lines`` mapping from station name to the lines that
    serve it, which is used to identify transfer stations.
    """

    def __init__(self) -> None:
        self._adjacency: dict[int, list[Edge]] = {}
        self._edge_count = 0
        self.station_lines: dict[str, list[str]] = {}

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return self._edge_count

    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it does not already exist."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Record the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering it under both endpoints.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, vertex: int) -> list[Edge]:
        """Return the edges incident to ``vertex`` (do not mutate the list)."""
        return self._adjacency.get(vertex, [])

    def vertices(self) -> list[int]:
        """Return all vertex numbers."""
        return list(self._adjacency.keys())

    def edges(self) -> Iterator[Edge]:
        """Yield each undirected edge exactly once."""
        for vertex, incident in self._adjacency.items():
            for edge in incident:
                if edge.source == vertex:
                    yield edge


@dataclass
class Station:
    """A subway station.

    Attributes:
        name: Official station name.
        station_id: Identifier string such as "S0001".
        station_number: Numeric vertex id used by the graph.
        is_transfer_station: True if the station is served by more than one line.
    """

    name: str
    station_id: str
    station_number: int
    is_transfer_station: bool = False


@dataclass
class Line:
    """A subway line.

    Attributes:
        name: Line name, e.g. "1号线".
        line_id: Identifier string such as "L01".
        station_sequence: Station names on the line in insertion order.
    """

    name: str
    line_id: str
    station_sequence: list[str] = field(default_factory=list)


@dataclass
class Path:
    """A computed route between two stations.

    Attributes:
        station_sequence: Station names from start to end.
        total_distance_meters: Sum of edge distances in meters.
        transfer_count: Number of line changes along the route.
        involved_lines: Unique line names in order of first use.
        edges: Edges traversed, in order.
        transfer_stations: Names of stations where a line change occurs.
    """

    station_sequence: list[str]
    total_distance_meters: float
    transfer_count: int
    involved_lines: list[str]
    edges: list[Edge] = field(default_factory=list)
    transfer_stations: list[str] = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a Path."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


class SubwayNetwork:
    """Container of the subway network model.

    Holds the ``Graph`` plus the mappings between official station names,
    station numbers and line objects. Also provides data-maintenance
    operations (adding lines, modifying stations, updating distances).
    """

    def __init__(
        self,
        name: str = "Beijing Subway",
        data_source_file: str = "",
        version: str = "1.0",
    ) -> None:
        self.name = name
        self.data_source_file = data_source_file
        self.version = version
        self.graph = Graph()
        self.stations: dict[str, Station] = {}
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.lines: dict[str, Line] = {}
        self.load_warnings: list[str] = []
        self._next_number = 1

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    @classmethod
    def from_data(cls, data: dict, data_source_file: str = "") -> "SubwayNetwork":
        """Build a network from the parsed subway_data.json content.

        Malformed stations or connections are skipped and recorded in
        ``load_warnings`` instead of aborting the whole load.
        """
        network = cls(data_source_file=data_source_file)
        for raw in data.get("stations", []):
            try:
                network.add_station(raw["name"], raw.get("lines", []))
            except (KeyError, ValueError, TypeError) as exc:
                network.load_warnings.append(f"Skipped station {raw!r}: {exc}")
        for raw in data.get("connections", []):
            try:
                network.add_connection(raw["source"], raw["dest"], raw["distance"], raw["line"])
            except (KeyError, ValueError, TypeError) as exc:
                network.load_warnings.append(f"Skipped connection {raw!r}: {exc}")
        return network

    # ------------------------------------------------------------------ #
    # Lookup helpers
    # ------------------------------------------------------------------ #
    def station_name(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_number(self, name: str) -> int:
        """Return the station number for an exact station name.

        Raises:
            ValueError: If the station is unknown.
        """
        if name not in self.station_to_number:
            raise ValueError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def resolve_station(self, raw: str) -> Optional[str]:
        """Map user input to the official station name, or None if unknown."""
        text = str(raw).strip()
        if not text:
            return None
        if text in self.stations:
            return text
        key = normalize_name(text)
        for name in self.stations:
            if normalize_name(name) == key:
                return name
        return None

    def resolve_line(self, raw: str) -> Optional[str]:
        """Map user input such as "Line 1" or "1号线" to an official line name."""
        text = str(raw).strip()
        if not text:
            return None
        if text in self.lines:
            return text
        key = normalize_name(text)
        for name in self.lines:
            if normalize_name(name) == key:
                return name
        match = re.fullmatch(r"line\s*(\d+)", text, re.IGNORECASE)
        if match:
            number = match.group(1)
            for name in self.lines:
                if re.search(rf"(?<!\d){number}号线", name) or re.search(
                    rf"line\s*{number}(?!\d)", name, re.IGNORECASE
                ):
                    return name
        return None

    def get_station_lines(self, name: str) -> list[str]:
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name: str) -> bool:
        """Return True if a station is served by more than one line."""
        return len(self.get_station_lines(name)) > 1

    def transfer_stations(self) -> list[str]:
        """Return names of all transfer (multi-line) stations."""
        return [name for name in self.stations if self.is_transfer_station(name)]

    def all_station_names(self) -> list[str]:
        """Return all official station names."""
        return list(self.stations.keys())

    def line_names(self) -> list[str]:
        """Return all line names."""
        return list(self.lines.keys())

    # ------------------------------------------------------------------ #
    # Construction primitives
    # ------------------------------------------------------------------ #
    def add_station(self, name: str, lines: list[str] | tuple = ()) -> int:
        """Add a station and return its newly assigned station number.

        Raises:
            ValueError: If the name is empty or already exists.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("Empty station name")
        if name in self.stations:
            raise ValueError(f"Duplicate station '{name}'")
        unique_lines = list(dict.fromkeys(str(line) for line in lines))
        number = self._next_number
        self._next_number += 1
        station = Station(
            name=name,
            station_id=f"S{number:04d}",
            station_number=number,
            is_transfer_station=len(unique_lines) > 1,
        )
        self.stations[name] = station
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, unique_lines)
        return number

    def add_connection(self, source_name: str, dest_name: str, distance: float, line: str) -> Edge:
        """Add a direct connection between two existing stations on a line.

        Raises:
            ValueError: If a station is unknown, the distance is not positive,
                or the endpoints are identical.
        """
        source_name = str(source_name).strip()
        dest_name = str(dest_name).strip()
        if source_name == dest_name:
            raise ValueError("A connection must join two different stations")
        source = self._number_of(source_name)
        dest = self._number_of(dest_name)
        distance = float(distance)
        if distance <= 0:
            raise ValueError(f"Distance must be positive, got {distance}")
        line = str(line)
        edge = Edge(source, dest, distance, line)
        self.graph.add_edge(edge)
        self._register_line(line, [source_name, dest_name])
        return edge

    def add_line(self, line_name: str, station_names: list[str], distances: list[float]) -> Line:
        """Add a new line through an ordered list of existing stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the line exists, too few stations are given, the
                distance count is wrong, or a station is unknown.
        """
        if line_name in self.lines:
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Expected one distance per consecutive station pair")
        for name in station_names:
            if name not in self.stations:
                raise ValueError(f"Unknown station '{name}'")
        # Register the line object first so that its sequence is complete.
        self.lines[line_name] = Line(name=line_name, line_id=f"L{len(self.lines) + 1:02d}")
        for index, distance in enumerate(distances):
            self.add_connection(station_names[index], station_names[index + 1], distance, line_name)
        for name in station_names:
            self.graph.set_station_lines(name, self.get_station_lines(name) + [line_name])
            self.stations[name].is_transfer_station = self.is_transfer_station(name)
        return self.lines[line_name]

    # ------------------------------------------------------------------ #
    # Maintenance
    # ------------------------------------------------------------------ #
    def modify_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[list[str]] = None,
    ) -> Station:
        """Rename a station and/or replace its list of lines.

        Raises:
            ValueError: If the station is unknown or the new name is taken.
        """
        if name not in self.stations:
            raise ValueError(f"Unknown station '{name}'")
        current = name
        if new_name is not None and new_name.strip() and new_name.strip() != name:
            target = new_name.strip()
            if target in self.stations:
                raise ValueError(f"Station '{target}' already exists")
            number = self.station_to_number.pop(name)
            station = self.stations.pop(name)
            station.name = target
            self.stations[target] = station
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(name, [])
            for line in self.lines.values():
                line.station_sequence = [target if s == name else s for s in line.station_sequence]
            current = target
        if lines is not None:
            unique = list(dict.fromkeys(str(line) for line in lines))
            self.graph.set_station_lines(current, unique)
        self.stations[current].is_transfer_station = self.is_transfer_station(current)
        return self.stations[current]

    def update_distance(self, source_name: str, dest_name: str, distance: float) -> int:
        """Update the distance of every connection between two stations.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is not positive, a station is unknown,
                or no connection exists between the two stations.
        """
        distance = float(distance)
        if distance <= 0:
            raise ValueError("Distance must be positive")
        source = self._number_of(source_name)
        dest = self._number_of(dest_name)
        updated = 0
        for edge in self.graph.adjacent(source):
            if edge.other(source) == dest:
                edge.distance = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"No connection between '{source_name}' and '{dest_name}'")
        return updated

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _number_of(self, name: str) -> int:
        if name not in self.station_to_number:
            raise ValueError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def _register_line(self, line: str, station_names: list[str]) -> None:
        if line not in self.lines:
            self.lines[line] = Line(name=line, line_id=f"L{len(self.lines) + 1:02d}")
        sequence = self.lines[line].station_sequence
        for name in station_names:
            if name not in sequence:
                sequence.append(name)
            current = self.get_station_lines(name)
            if line not in current:
                self.graph.set_station_lines(name, current + [line])
        for name in station_names:
            if name in self.stations:
                self.stations[name].is_transfer_station = self.is_transfer_station(name)
