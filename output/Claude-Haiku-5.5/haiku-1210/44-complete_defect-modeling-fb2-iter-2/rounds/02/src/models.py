"""Core data structures: edges, the weighted graph, and route results."""

from dataclasses import dataclass


class Edge:
    """An undirected weighted connection between two stations on one subway line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters.
        line: name of the subway line the connection belongs to.
    The edge weight used by path search is the distance.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path computation (meters)."""
        return self.distance

    def other_end(self, node):
        """Return the endpoint opposite to ``node``."""
        return self.dest if node == self.source else self.source

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller (see network.build_graph);
    the graph only stores them.
    """

    def __init__(self):
        self.adjacency_list = {}      # station number -> list[Edge]
        self.station_to_number = {}   # station name -> station number
        self.number_to_name = {}      # station number -> station name
        self.station_lines = {}       # station name -> list[line name]
        self.node_count = 0
        self.edge_count = 0

    def _ensure_node(self, number):
        if number not in self.adjacency_list:
            self.adjacency_list[number] = []
            self.node_count += 1

    def add_station(self, name, number, lines=None):
        """Register a station with its caller-assigned number and lines."""
        if name in self.station_to_number and self.station_to_number[name] != number:
            raise ValueError(f"Station '{name}' already has a different number")
        if number in self.number_to_name and self.number_to_name[number] != name:
            raise ValueError(f"Number {number} is already used by another station")
        self.station_to_number[name] = number
        self.number_to_name[number] = name
        self._ensure_node(number)
        if lines is not None:
            self.set_station_lines(name, lines)
        else:
            self.station_lines.setdefault(name, [])

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge to the adjacency lists of both endpoints."""
        self._ensure_node(edge.source)
        self._ensure_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        if edge.dest != edge.source:
            self.adjacency_list[edge.dest].append(edge)
        self.edge_count += 1

    def neighbors(self, number):
        """Return the list of edges incident to a station number."""
        return self.adjacency_list.get(number, [])

    def get_name(self, number):
        """Return the station name for a number, or None."""
        return self.number_to_name.get(number)

    def get_number(self, name):
        """Return the station number for a name, or None."""
        return self.station_to_number.get(name)

    def has_station(self, name):
        """Return True if the station name is part of the graph."""
        return name in self.station_to_number

    def lines_of(self, name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(name, []))

    def all_lines(self):
        """Return a sorted list of every line name in the graph."""
        lines = set()
        for station_lines in self.station_lines.values():
            lines.update(station_lines)
        for edge_list in self.adjacency_list.values():
            for edge in edge_list:
                lines.add(edge.line)
        return sorted(lines)


@dataclass
class Route:
    """A computed journey between two stations."""

    start: str
    end: str
    stations: list                 # ordered station names, start to end
    segments: list                 # dicts: line, start, end, stations, distance_m
    transfers: list                # dicts: station, from_line, to_line
    lines: list                    # involved line names, in order of first use
    total_distance_m: float
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float
