"""
Core domain models for the Beijing Subway fare calculation system.

Contains the station/line/connection data structures, the weighted directed
graph used by the path finder, and the route/query result objects.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Station:
    """A subway station as seen by the rest of the program."""

    name: str
    station_id: str
    is_transfer: bool = False


@dataclass
class Line:
    """A subway line together with its ordered station sequence."""

    name: str
    line_id: str
    station_sequence: list = field(default_factory=list)  # list[Station]


class Edge:
    """
    A directed, weighted connection between two stations.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: physical distance in meters (also used as the graph weight).
        line: name of the subway line that operates this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Graph weight of this edge (the actual distance in meters)."""
        return self.distance

    def __repr__(self):
        return (f"Edge(source={self.source}, dest={self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """
    Weighted directed graph of subway stations.

    Vertices are station numbers (assigned by the caller). Each connection is
    stored only in the direction it was added. Station-to-line membership is
    kept separately, keyed by station name.
    """

    def __init__(self):
        # station name -> list of line names serving that station
        self.station_lines = {}
        # station number -> list of outgoing edges
        self._adjacency = {}

    def add_vertex(self, number):
        """Ensure a station number exists as a vertex of the graph."""
        self._adjacency.setdefault(number, [])

    def has_vertex(self, number):
        """Return True if the station number is a vertex of the graph."""
        return number in self._adjacency

    def vertices(self):
        """Return the list of all station numbers in the graph."""
        return list(self._adjacency)

    def set_station_lines(self, station_name, lines):
        """Set (replace) the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoint vertices if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)

    def adjacent(self, number):
        """Return the outgoing edges of a station number."""
        return self._adjacency.get(number, [])

    def edges(self):
        """Yield every edge in the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    def update_edge_distance(self, source, dest, distance, line=None):
        """
        Update the distance of the edge(s) from source to dest.

        Returns the number of edges that were updated.
        """
        changed = 0
        for edge in self._adjacency.get(source, []):
            if edge.dest == dest and (line is None or edge.line == line):
                edge.distance = distance
                changed += 1
        return changed

    @property
    def num_vertices(self):
        return len(self._adjacency)

    @property
    def num_edges(self):
        return sum(len(edges) for edges in self._adjacency.values())


@dataclass
class Transfer:
    """A line change made at a station during a journey."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """The result of a path query: stations, edges, distance and transfers."""

    station_names: list
    edges: list                      # list[Edge]
    total_distance_meters: float
    transfer_count: int
    lines_involved: list
    transfers: list = field(default_factory=list)  # list[Transfer]

    def line_segments(self):
        """
        Group consecutive edges operated by the same line.

        Returns a list of tuples (line, start_station, end_station, hops).
        """
        segments = []
        if not self.edges:
            return segments
        seg_start = 0
        for i in range(1, len(self.edges) + 1):
            if i == len(self.edges) or self.edges[i].line != self.edges[seg_start].line:
                segments.append((
                    self.edges[seg_start].line,
                    self.station_names[seg_start],
                    self.station_names[i],
                    i - seg_start,
                ))
                seg_start = i
        return segments


@dataclass
class Query:
    """A passenger query as entered through the CLI."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None
