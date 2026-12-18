"""Graph and subway network data models.

Station numbers (integers) are used as graph node identifiers. They are
assigned by ``SubwayNetwork`` (the caller of ``Graph``), not by ``Graph``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str):
        if source == dest:
            raise ValueError("self-loop edges are not allowed")
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by shortest-path algorithms (meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge({self.source}, {self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    The graph stores integer node identifiers. Station name information is
    kept in ``station_lines`` for convenience of lookups.
    """

    def __init__(self):
        self._adj: dict[int, list[Edge]] = {}
        self._edge_count = 0
        self.station_lines: dict[str, list[str]] = {}

    def add_node(self, vertex: int) -> None:
        """Ensure ``vertex`` exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_node(self, vertex: int) -> bool:
        """Return True if ``vertex`` is a node of the graph."""
        return vertex in self._adj

    def nodes(self) -> list[int]:
        """Return all node identifiers."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name: str, lines: list[str]) -> None:
        """Record the subway lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge to the graph."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, vertex: int) -> list[Edge]:
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    @property
    def node_count(self) -> int:
        """Number of nodes in the graph."""
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        """Number of edges in the graph."""
        return self._edge_count


@dataclass(frozen=True)
class Station:
    """A subway station, possibly served by several lines."""

    station_id: str
    name: str
    lines: tuple

    @property
    def is_transfer_station(self) -> bool:
        """True if the station is an interchange of two or more lines."""
        return len(self.lines) > 1


@dataclass(frozen=True)
class Line:
    """A subway line."""

    line_name: str
    line_code: str
    is_operational: bool = True


class SubwayNetwork:
    """Subway network built from the raw dataset dictionary.

    Responsibilities:
        * assign station numbers and build the weighted ``Graph``;
        * provide station name lookups and standardization;
        * record problems found while building (``build_issues``).
    """

    def __init__(self, data: dict, name: str = "Beijing Subway",
                 data_source: str = "subway_data.json"):
        self.name = name
        self.data_source = data_source
        self.last_updated = datetime.now()
        self.raw_data = data
        self.stations: dict[str, Station] = {}
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.graph = Graph()
        self.build_issues: list[str] = []
        self._build()

    def _build(self) -> None:
        """Populate stations and graph edges from ``raw_data``."""
        for entry in self.raw_data.get("stations", []):
            name = str(entry.get("name", "")).strip()
            if not name:
                self.build_issues.append("station entry without a name skipped")
                continue
            if name in self.station_to_number:
                self.build_issues.append(f"duplicate station '{name}' skipped")
                continue
            lines: list[str] = []
            for line in entry.get("lines", []):
                line_name = str(line).strip()
                if line_name and line_name not in lines:
                    lines.append(line_name)
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.stations[name] = Station(f"S{number:04d}", name, tuple(lines))
            self.graph.add_node(number)
            self.graph.set_station_lines(name, lines)

        for index, conn in enumerate(self.raw_data.get("connections", [])):
            try:
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                line = str(conn["line"]).strip()
                distance = int(conn["distance"])
            except (KeyError, TypeError, ValueError) as exc:
                self.build_issues.append(f"connection #{index} malformed: {exc}")
                continue
            if src not in self.station_to_number or dst not in self.station_to_number:
                self.build_issues.append(
                    f"connection {src} - {dst} references an unknown station")
                continue
            try:
                edge = Edge(self.station_to_number[src],
                            self.station_to_number[dst], distance, line)
            except ValueError as exc:
                self.build_issues.append(f"connection {src} - {dst} invalid: {exc}")
                continue
            self.graph.add_edge(edge)

    # ----- lookups -------------------------------------------------------
    def has_station(self, name: str) -> bool:
        """Return True if the canonical station name exists."""
        return name in self.stations

    def standardize_station_name(self, name) -> str | None:
        """Map user input to an official station name, or None if unknown.

        Matching is done after trimming whitespace, first exactly and then
        case-insensitively.
        """
        if not isinstance(name, str):
            return None
        stripped = name.strip()
        if stripped in self.stations:
            return stripped
        folded = stripped.casefold()
        for official in self.stations:
            if official.casefold() == folded:
                return official
        return None

    def number_of(self, name: str) -> int:
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name: str) -> list[str]:
        """Return the lines serving a station."""
        return list(self.stations[name].lines)

    def station_names(self) -> list[str]:
        """Return all official station names, sorted."""
        return sorted(self.stations)

    def transfer_stations(self) -> list[str]:
        """Return names of stations served by more than one line."""
        return sorted(s.name for s in self.stations.values()
                      if s.is_transfer_station)

    def line_names(self) -> list[str]:
        """Return all line names known to the network, sorted."""
        names: set[str] = set()
        for station in self.stations.values():
            names.update(station.lines)
        for conn in self.raw_data.get("connections", []):
            line = conn.get("line") if isinstance(conn, dict) else None
            if line:
                names.add(str(line).strip())
        return sorted(names)
