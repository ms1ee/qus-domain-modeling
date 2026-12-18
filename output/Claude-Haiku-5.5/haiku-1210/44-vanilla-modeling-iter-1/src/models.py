"""Core domain models for the Beijing Subway fare system.

This module contains the weighted undirected graph (``Edge`` and ``Graph``),
station and line records, the computed ``Path`` result, the ``Query`` record,
and ``SubwayNetwork`` which converts the raw JSON dataset into graph-ready
structures with numeric station identifiers.
"""

import copy
from collections import deque
from dataclasses import dataclass, field

# Time penalty applied per transfer when estimating travel time (minutes).
TRANSFER_TIME_SECONDS = 300


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the graph weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self) -> float:
        """Graph weight of the edge (equal to the distance in meters)."""
        return self.distance

    def other_end(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller (see ``SubwayNetwork``).
    ``station_lines`` maps station names to the lines serving them.
    """

    def __init__(self):
        self._adjacency = {}
        self._edges = []
        self.station_lines = {}

    def add_vertex(self, vertex) -> None:
        """Register a vertex (station number) if it is not present yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def set_station_lines(self, station_name, lines) -> None:
        """Record the lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, registering both endpoints as vertices.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex) -> list:
        """Return the list of edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def neighbors(self, vertex):
        """Yield ``(neighbour_vertex, edge)`` pairs for ``vertex``."""
        for edge in self.adjacent(vertex):
            yield edge.other_end(vertex), edge

    def get_edges_between(self, u, v) -> list:
        """Return all edges directly connecting ``u`` and ``v``."""
        return [edge for edge in self.adjacent(u) if edge.other_end(u) == v]

    def vertices(self) -> list:
        """Return all vertex identifiers."""
        return list(self._adjacency)

    def edges(self) -> list:
        """Return all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def vertex_count(self) -> int:
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        return len(self._edges)


@dataclass
class Station:
    """A subway station. Interchange stations serve more than one line."""

    name: str
    number: int
    lines: list = field(default_factory=list)

    @property
    def is_transfer(self) -> bool:
        """True if the station is a multi-line interchange."""
        return len(self.lines) > 1


@dataclass
class TransferStation:
    """A transfer point encountered along a path."""

    name: str
    interchange_lines: list = field(default_factory=list)
    transfer_time_seconds: int = TRANSFER_TIME_SECONDS


@dataclass
class Line:
    """A subway line with its ordered station names."""

    name: str
    line_code: str
    station_sequence: list = field(default_factory=list)


@dataclass
class Query:
    """A user query: origin, destination and search options."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: object = None
    line_preference: object = None


@dataclass
class Path:
    """The result of a route calculation."""

    station_names: list
    station_numbers: list
    edges: list
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    lines_used: list = field(default_factory=list)
    transfer_stations: list = field(default_factory=list)


def normalize_name(text: str) -> str:
    """Build a lookup key for station-name standardization.

    The key ignores case, whitespace and punctuation, so that inputs such as
    ``"xi zhimen"`` or ``"Xi-Zhimen"`` map to the official station name.
    """
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _line_code(line_name: str) -> str:
    """Derive a short code for a line, e.g. 'Line 1' -> 'L1'."""
    if line_name.startswith("Line "):
        return "L" + line_name[len("Line "):].strip()
    return "".join(word[0] for word in line_name.split() if word).upper()


def _ordered_stations(adjacency: dict, station_order: list) -> list:
    """Return station names of one line in travel order (BFS from endpoints).

    Endpoints (degree-1 stations) are used as starting points where possible,
    so a linear line is listed from one terminus to the other.
    """
    candidates = [name for name in station_order if name in adjacency]
    candidates.sort(key=lambda name: len(adjacency[name]) != 1)  # endpoints first
    visited = []
    seen = set()
    for start in candidates:
        if start in seen:
            continue
        seen.add(start)
        queue = deque([start])
        while queue:
            current = queue.popleft()
            visited.append(current)
            for neighbour in sorted(adjacency[current]):
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
    return visited


class SubwayNetwork:
    """The Beijing Subway network built from the raw dataset.

    Assigns integer station numbers, builds the ``Graph``, derives the line
    records and provides standardized station-name lookup.
    """

    def __init__(self, data, name="Beijing Subway", version="1.0", data_source_path=""):
        self.name = name
        self.version = version
        self.data_source_path = data_source_path
        self.raw_data = copy.deepcopy(data)
        self.stations = {}          # station name -> Station
        self.station_to_number = {}  # station name -> station number
        self.number_to_name = {}     # station number -> station name
        self.lines = {}              # line name -> Line
        self.graph = Graph()
        self.skipped_connections = []  # connections that could not be modelled
        self._normalized_index = {}
        self._build()

    def _build(self) -> None:
        data = self.raw_data
        next_number = 1
        for entry in data.get("stations", []):
            name = entry.get("name")
            if not name:
                continue
            if name in self.stations:
                # Duplicate station entry: merge its line memberships.
                existing = self.stations[name].lines
                for line in entry.get("lines", []):
                    if line not in existing:
                        existing.append(line)
                continue
            station = Station(name=name, number=next_number, lines=list(entry.get("lines", [])))
            self.stations[name] = station
            self.station_to_number[name] = next_number
            self.number_to_name[next_number] = name
            self._normalized_index.setdefault(normalize_name(name), name)
            self.graph.add_vertex(next_number)
            next_number += 1

        for name, station in self.stations.items():
            self.graph.set_station_lines(name, station.lines)

        line_adjacency = {}
        for station in self.stations.values():
            for line in station.lines:
                line_adjacency.setdefault(line, {})

        for conn in data.get("connections", []):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            distance = conn.get("distance")
            if (
                src not in self.station_to_number
                or dst not in self.station_to_number
                or src == dst
                or not _is_number(distance)
                or line is None
            ):
                self.skipped_connections.append(conn)
                continue
            self.graph.add_edge(
                Edge(self.station_to_number[src], self.station_to_number[dst], distance, line)
            )
            adjacency = line_adjacency.setdefault(line, {})
            adjacency.setdefault(src, set()).add(dst)
            adjacency.setdefault(dst, set()).add(src)

        for line_name, adjacency in line_adjacency.items():
            sequence = _ordered_stations(adjacency, list(self.stations))
            self.lines[line_name] = Line(line_name, _line_code(line_name), sequence)

    # ----- lookup helpers -------------------------------------------------

    def resolve_station_name(self, text):
        """Return the official station name matching ``text``, or None.

        Exact matches are preferred; otherwise a normalized comparison
        (case, spaces and punctuation ignored) is used.
        """
        if text is None:
            return None
        candidate = text.strip()
        if not candidate:
            return None
        if candidate in self.stations:
            return candidate
        key = normalize_name(candidate)
        if not key:
            return None
        return self._normalized_index.get(key)

    def has_station(self, name) -> bool:
        return name in self.stations

    def number_of(self, name) -> int:
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number) -> str:
        """Return the official station name for a station number."""
        return self.number_to_name[number]

    def station_names(self) -> list:
        """Return all official station names in data order."""
        return list(self.stations)

    def line_names(self) -> list:
        """Return all line names, sorted alphabetically."""
        return sorted(self.lines)

    def get_line(self, name):
        return self.lines.get(name)

    def get_station_lines(self, name) -> list:
        """Return the lines serving a station (empty list if unknown)."""
        station = self.stations.get(name)
        return list(station.lines) if station else []

    def transfer_stations(self) -> list:
        """Return all stations that are multi-line interchanges."""
        return [station for station in self.stations.values() if station.is_transfer]
