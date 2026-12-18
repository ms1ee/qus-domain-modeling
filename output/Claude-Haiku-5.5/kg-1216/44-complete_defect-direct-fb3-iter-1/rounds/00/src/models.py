"""Graph and subway network data models.

The Graph class is a weighted undirected graph whose vertices are integer
station numbers. Station numbers are assigned by the caller (SubwayNetwork),
never by Graph itself.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual distance in meters (also exposed as ``weight``).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self) -> str:
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        adj: dict mapping station number -> list of incident Edge objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self) -> None:
        self.adj: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self._edge_count = 0

    def add_vertex(self, vertex: int) -> None:
        """Register a vertex (station number) if it is not present yet."""
        self.adj.setdefault(vertex, [])

    def add_edge(self, edge: Edge) -> None:
        """Add an undirected edge to the graph."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self.adj[edge.dest].append(edge)
        self._edge_count += 1

    def neighbors(self, vertex: int) -> List[Edge]:
        """Return the list of edges incident to ``vertex``."""
        return self.adj.get(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        return vertex in self.adj

    def vertices(self) -> List[int]:
        return list(self.adj.keys())

    def edges(self) -> List[Edge]:
        """Return every edge exactly once."""
        result: List[Edge] = []
        for vertex, incident in self.adj.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    @property
    def num_vertices(self) -> int:
        return len(self.adj)

    @property
    def num_edges(self) -> int:
        return self._edge_count

    def set_station_lines(self, station_name: str, lines: Iterable[str]) -> None:
        """Associate a station name with the lines serving it."""
        self.station_lines[station_name] = list(lines)


class SubwayNetwork:
    """Subway network built on top of a Graph.

    Maintains the mapping between station names and station numbers, and
    provides convenient queries about stations and lines.
    """

    def __init__(self) -> None:
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self._line_stations: Dict[str, set] = {}
        self._next_number = 0

    def add_station(self, name: str, lines: Iterable[str] = ()) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        if not isinstance(name, str) or not name:
            raise ValueError("Station name must be a non-empty string")
        if name in self.station_to_number:
            number = self.station_to_number[name]
            merged = list(self.graph.station_lines.get(name, []))
        else:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            merged = []
        for line in lines:
            line = str(line)
            if line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        for line in merged:
            self._line_stations.setdefault(line, set()).add(name)
        return number

    def add_connection(self, source_name: str, dest_name: str, distance: float, line: str) -> None:
        """Add an undirected connection between two known stations."""
        if source_name not in self.station_to_number:
            raise ValueError(f"Unknown station: {source_name!r}")
        if dest_name not in self.station_to_number:
            raise ValueError(f"Unknown station: {dest_name!r}")
        edge = Edge(
            self.station_to_number[source_name],
            self.station_to_number[dest_name],
            distance,
            line,
        )
        self.graph.add_edge(edge)
        self._line_stations.setdefault(line, set()).update((source_name, dest_name))

    def has_station(self, name: str) -> bool:
        return name in self.station_to_number

    def station_number(self, name: str) -> int:
        return self.station_to_number[name]

    def station_name(self, number: int) -> str:
        return self.number_to_station[number]

    def station_names(self) -> List[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number.keys())

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def line_names(self) -> List[str]:
        """Return all known line names sorted alphabetically."""
        return sorted(self._line_stations.keys())

    def stations_on_line(self, line: str) -> List[str]:
        """Return the sorted names of stations served by a line."""
        return sorted(self._line_stations.get(line, set()))

    def transfer_stations(self) -> List[str]:
        """Return the names of stations served by more than one line."""
        return sorted(
            name for name, lines in self.graph.station_lines.items() if len(lines) > 1
        )

    def find_station_edge(self, source_name: str, dest_name: str) -> Optional[Edge]:
        """Return any edge between two stations, or None if none exists."""
        if source_name not in self.station_to_number or dest_name not in self.station_to_number:
            return None
        src = self.station_to_number[source_name]
        dst = self.station_to_number[dest_name]
        for edge in self.graph.neighbors(src):
            if edge.other(src) == dst:
                return edge
        return None
