"""Domain models for the Beijing Subway network.

Contains the weighted undirected ``Graph`` used by the path finder, the
``SubwayNetwork`` facade that maps station names to graph vertices (station
numbers) and supports data management, and simple ``Station`` / ``Line``
records.
"""

from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence

import data_loader


class Edge:
    """Undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Actual distance in meters (used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if source == dest:
            raise ValueError("An edge cannot connect a station to itself")
        if distance <= 0:
            raise ValueError("Edge distance must be positive")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return (f"Edge(source={self.source}, dest={self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Vertices are station numbers (assigned by the caller). The graph also
    keeps ``station_lines``, mapping station names to the lines serving them,
    which is used to identify transfer stations.
    """

    def __init__(self) -> None:
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}

    @property
    def vertex_count(self) -> int:
        """Number of vertices (stations)."""
        return len(self._adjacency)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges (connections)."""
        return self._edge_count

    @property
    def adjacency_list(self) -> Dict[int, List[Edge]]:
        """Adjacency lists keyed by station number."""
        return self._adjacency

    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def set_station_lines(self, station_name: str, lines: Sequence[str]) -> None:
        """Set the (de-duplicated, order-preserving) lines serving a station."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edge_count += 1

    def neighbors(self, vertex: int) -> List[Edge]:
        """Return the edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def edges_between(self, a: int, b: int) -> List[Edge]:
        """Return all edges directly connecting vertices ``a`` and ``b``."""
        return [edge for edge in self._adjacency.get(a, []) if edge.other(a) == b]

    def edges(self) -> Iterator[Edge]:
        """Iterate over every edge exactly once."""
        for vertex, incident in self._adjacency.items():
            for edge in incident:
                if edge.source == vertex:
                    yield edge

    def vertices(self) -> List[int]:
        """Return all vertex numbers."""
        return list(self._adjacency)


@dataclass
class Station:
    """Station record."""

    station_number: int
    name: str
    lines: List[str] = field(default_factory=list)

    @property
    def is_transfer_station(self) -> bool:
        """A station serving more than one line is a transfer station."""
        return len(self.lines) > 1


@dataclass
class Line:
    """Subway line record with its ordered station sequence."""

    name: str
    line_number: str
    station_sequence: List[str] = field(default_factory=list)


def _line_number_of(line_name: str) -> str:
    """Derive a short line identifier from a line name (e.g. 'Line 1' -> '1')."""
    if line_name.startswith("Line "):
        return line_name.split()[-1]
    return line_name


class SubwayNetwork:
    """Facade over the subway graph with station/line data management.

    Station numbers are assigned in insertion order (0, 1, 2, ...). Station
    names are the public identifiers used by the CLI and reports.
    """

    def __init__(self, name: str = "Beijing Subway", data_source: str = "",
                 data_file: str = "") -> None:
        self.name = name
        self.data_source = data_source
        self.data_file = data_file
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.load_warnings: List[str] = []

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @classmethod
    def from_data(cls, data: dict, name: str = "Beijing Subway",
                  data_source: str = "subway_data.json",
                  data_file: Optional[str] = None) -> "SubwayNetwork":
        """Build a network from the parsed dataset dictionary.

        Connections that reference a station missing from the ``stations``
        list create that station (with the connection's line) so that no
        connection is dropped. Other invalid entries are skipped and reported
        in ``load_warnings``.
        """
        network = cls(name, data_source, data_file or data_loader.DATA_FILE_PATH)
        for entry in data.get("stations", []):
            try:
                network.add_station(entry["name"], entry.get("lines", []))
            except (KeyError, TypeError, ValueError) as exc:
                network.load_warnings.append(f"Skipped invalid station entry {entry!r}: {exc}")
        for entry in data.get("connections", []):
            try:
                source = entry["source"]
                dest = entry["dest"]
                line = entry["line"]
                if isinstance(source, str) and source not in network.station_to_number:
                    network.add_station(source, [line])
                if isinstance(dest, str) and dest not in network.station_to_number:
                    network.add_station(dest, [line])
                network.add_connection(source, dest, entry["distance"], line)
            except (KeyError, TypeError, ValueError) as exc:
                network.load_warnings.append(f"Skipped invalid connection {entry!r}: {exc}")
        return network

    @classmethod
    def from_file(cls, path: Optional[str] = None) -> "SubwayNetwork":
        """Load the dataset from ``path`` (default: the bundled JSON file)."""
        path = path or data_loader.DATA_FILE_PATH
        data = data_loader.load_subway_data(path)
        return cls.from_data(data, data_file=path)

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def has_station(self, name: str) -> bool:
        """Return True if a station with this exact name exists."""
        return name in self.station_to_number

    def get_number(self, name: str) -> int:
        """Return the station number for a station name (KeyError if unknown)."""
        return self.station_to_number[name]

    def get_name(self, number: int) -> str:
        """Return the station name for a station number (KeyError if unknown)."""
        return self.number_to_station[number]

    def station_names(self) -> List[str]:
        """All station names in number order."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def lines_of(self, name: str) -> List[str]:
        """Lines serving a station (copy)."""
        return list(self.graph.station_lines.get(name, []))

    def get_station(self, name: str) -> Station:
        """Return a ``Station`` record for a station name."""
        number = self.get_number(name)
        return Station(station_number=number, name=name, lines=self.lines_of(name))

    def line_names(self) -> List[str]:
        """Sorted names of all lines that have at least one connection."""
        return sorted({edge.line for edge in self.graph.edges()})

    def get_line(self, line_name: str) -> Optional[Line]:
        """Return the ordered station sequence of a line, or None if unknown.

        The sequence is derived from the line's connections, starting at an
        end station (or the lexicographically first station for loops).
        """
        adjacency: Dict[str, List[str]] = {}
        for edge in self.graph.edges():
            if edge.line != line_name:
                continue
            a = self.number_to_station[edge.source]
            b = self.number_to_station[edge.dest]
            adjacency.setdefault(a, []).append(b)
            adjacency.setdefault(b, []).append(a)
        if not adjacency:
            return None

        ends = sorted(s for s, nbrs in adjacency.items() if len(nbrs) == 1)
        start = ends[0] if ends else sorted(adjacency)[0]
        sequence = [start]
        visited = {start}
        current = start
        while True:
            unvisited = [n for n in adjacency[current] if n not in visited]
            if not unvisited:
                break
            current = unvisited[0]
            visited.add(current)
            sequence.append(current)
        return Line(name=line_name, line_number=_line_number_of(line_name),
                    station_sequence=sequence)

    def transfer_stations(self) -> List[str]:
        """Names of stations served by more than one line, in number order."""
        return [name for name in self.station_names() if len(self.lines_of(name)) > 1]

    # ------------------------------------------------------------------
    # Data management
    # ------------------------------------------------------------------
    def add_station(self, name: str, lines: Sequence[str] = ()) -> int:
        """Add a station, or merge new lines into an existing station.

        Returns:
            The station number.
        """
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Station name must be a non-empty string")
        name = name.strip()
        if name in self.station_to_number:
            number = self.station_to_number[name]
            existing = self.graph.station_lines.get(name, [])
        else:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            existing = []
        self.graph.set_station_lines(name, existing + [str(line) for line in lines])
        return number

    def add_connection(self, source: str, dest: str, distance, line: str) -> Edge:
        """Add a connection between two existing stations on a line.

        Raises:
            ValueError: On unknown stations, self-loops, invalid distances,
                empty line names or duplicate connections on the same line.
        """
        if source not in self.station_to_number:
            raise ValueError(f"Unknown station '{source}'")
        if dest not in self.station_to_number:
            raise ValueError(f"Unknown station '{dest}'")
        if source == dest:
            raise ValueError("A connection must join two different stations")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError(f"Invalid distance {distance!r}; must be a positive number")
        if not line:
            raise ValueError("Connection line name must be non-empty")

        a = self.station_to_number[source]
        b = self.station_to_number[dest]
        for existing in self.graph.edges_between(a, b):
            if existing.line == line:
                raise ValueError(f"Duplicate connection {source} - {dest} on {line}")

        edge = Edge(a, b, distance, line)
        self.graph.add_edge(edge)
        for station in (source, dest):
            current = self.graph.station_lines.get(station, [])
            if line not in current:
                self.graph.set_station_lines(station, current + [line])
        return edge

    def add_line(self, line_name: str, station_names: Sequence[str],
                 distances: Sequence) -> Line:
        """Add a new line with its ordered stations and segment distances.

        Stations that do not exist yet are created; existing stations gain the
        new line (transfer stations).
        """
        if not line_name or not line_name.strip():
            raise ValueError("Line name must be non-empty")
        line_name = line_name.strip()
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("Station sequence contains duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise ValueError(f"Invalid distance {distance!r}; must be a positive number")

        for station in station_names:
            self.add_station(station, [line_name])
        for index, distance in enumerate(distances):
            self.add_connection(station_names[index], station_names[index + 1],
                                distance, line_name)
        return self.get_line(line_name)

    def update_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[Sequence[str]] = None) -> None:
        """Modify a station's name and/or served lines.

        Station numbers and connections are preserved.
        """
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station '{name}'")
        number = self.station_to_number[name]

        if new_name is not None and new_name.strip() != name:
            new_name = new_name.strip()
            if not new_name:
                raise ValueError("New station name must be non-empty")
            if new_name in self.station_to_number:
                raise ValueError(f"Station '{new_name}' already exists")
            del self.station_to_number[name]
            self.station_to_number[new_name] = number
            self.number_to_station[number] = new_name
            current_lines = self.graph.station_lines.pop(name, [])
            self.graph.set_station_lines(new_name, current_lines)
            name = new_name

        if lines is not None:
            new_lines = [str(line) for line in lines]
            if not new_lines:
                raise ValueError("A station must belong to at least one line")
            used = {edge.line for edge in self.graph.neighbors(number)}
            missing = used - set(new_lines)
            if missing:
                raise ValueError(f"Lines still in use at '{name}': {sorted(missing)}")
            self.graph.set_station_lines(name, new_lines)

    def update_distance(self, source: str, dest: str, distance,
                        line: Optional[str] = None) -> int:
        """Update the distance of the connection(s) between two stations.

        Returns:
            The number of connections updated.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is invalid.
        """
        if source not in self.station_to_number or dest not in self.station_to_number:
            raise KeyError("Unknown station in distance update")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError(f"Invalid distance {distance!r}; must be a positive number")
        a = self.station_to_number[source]
        b = self.station_to_number[dest]
        edges = self.graph.edges_between(a, b)
        if line is not None:
            edges = [edge for edge in edges if edge.line == line]
        if not edges:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        for edge in edges:
            edge.distance = distance
        return len(edges)
