"""Core graph data structures and network model for the Beijing Subway.

Station numbers (ints) are the vertices of the weighted undirected graph.
Station names are mapped to numbers by :class:`SubwayNetwork`, which is the
caller that assigns numbers; :class:`Graph` itself never assigns them.
"""

from __future__ import annotations

import re
import unicodedata


class SubwayError(Exception):
    """Base class for all subway application errors."""


class DataLoadError(SubwayError):
    """Raised when the subway data file cannot be read or is malformed."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be resolved to a known station."""


class InvalidQueryError(SubwayError):
    """Raised when user input is malformed or logically invalid."""


class NoPathError(SubwayError):
    """Raised when no route satisfies the query constraints."""


class Edge:
    """A weighted, undirected connection between two stations.

    ``source`` and ``dest`` are station numbers. ``weight`` equals the
    physical distance in meters. ``line`` is the subway line name the
    connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = str(line)

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (meters)."""
        return self.distance

    def reversed(self) -> "Edge":
        """Return a copy of this edge pointing in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self) -> str:
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"{self.distance}, {self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Every undirected connection is stored twice: once in the adjacency list
    of its source (as the edge itself) and once in the adjacency list of its
    destination (as a reversed copy), so traversal is always ``O(degree)``.
    """

    def __init__(self):
        # station number -> list of Edge objects whose ``source`` is that station
        self.adjacency: dict[int, list[Edge]] = {}
        # station name -> list of line names serving that station
        self.station_lines: dict[str, list[str]] = {}
        self._edge_count = 0

    @property
    def vertex_count(self) -> int:
        """Number of stations (vertices) in the graph."""
        return len(self.adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected connections (edges) in the graph."""
        return self._edge_count

    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it is not already present."""
        self.adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self.adjacency

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge between ``edge.source`` and ``edge.dest``."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def neighbors(self, vertex: int) -> list[Edge]:
        """Return the outgoing edges (``source == vertex``) of a vertex."""
        return self.adjacency.get(vertex, [])

    def edges(self):
        """Yield each undirected edge exactly once."""
        for vertex, edge_list in self.adjacency.items():
            for edge in edge_list:
                if edge.source < edge.dest:
                    yield edge

    def set_station_lines(self, station_name: str, lines) -> None:
        """Record the lines serving a station (duplicates removed, order kept)."""
        unique = list(dict.fromkeys(str(line) for line in lines))
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name: str) -> list[str]:
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name: str) -> bool:
        """A station is an interchange if more than one line serves it."""
        return len(self.station_lines.get(station_name, [])) > 1


class SubwayNetwork:
    """Subway network facade: graph plus station name/number mappings.

    Station numbers are assigned sequentially by :meth:`add_station`.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self._next_number = 0

    def add_station(self, name: str, lines=()) -> int:
        """Register a station (or merge lines into an existing one)."""
        if name in self.station_to_number:
            number = self.station_to_number[name]
            merged = self.graph.get_station_lines(name) + list(lines)
            self.graph.set_station_lines(name, merged)
            return number
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, lines)
        return number

    def has_station(self, name: str) -> bool:
        """Return True if a station with this exact name exists."""
        return name in self.station_to_number

    def number_of(self, name: str) -> int:
        """Return the station number for an exact station name."""
        try:
            return self.station_to_number[name]
        except KeyError:
            raise StationNotFoundError(f"Unknown station '{name}'") from None

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_names(self) -> list[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def lines_of(self, station_name: str) -> list[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(station_name)

    def line_names(self) -> list[str]:
        """Return all line names known to the network, sorted."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def resolve_station_name(self, raw: str | None) -> str | None:
        """Standardize user input to an official station name.

        Normalizes Unicode form, collapses whitespace, and tolerates case
        differences and a trailing '站'. Returns None if no station matches.
        """
        if raw is None:
            return None
        text = unicodedata.normalize("NFKC", str(raw)).strip()
        text = re.sub(r"\s+", " ", text)
        if not text:
            return None
        candidates = [text]
        if text.endswith("站") and len(text) > 1:
            candidates.append(text[:-1].strip())
        names = self.station_names()
        for candidate in candidates:
            if candidate in self.station_to_number:
                return candidate
        for candidate in candidates:
            folded = candidate.casefold()
            for name in names:
                if name.casefold() == folded:
                    return name
        return None
