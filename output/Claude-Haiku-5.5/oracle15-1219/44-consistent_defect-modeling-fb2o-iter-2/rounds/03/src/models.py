"""Core graph model classes used by the subway network."""

from dataclasses import dataclass, field


class Edge:
    """A directed, weighted connection between two station numbers.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by the shortest-path algorithm (the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted directed graph of subway stations.

    Station numbers are assigned by the caller (see DataManager); the graph
    only stores adjacency lists keyed by those numbers. Station line
    affiliations are stored by station name in ``station_lines``.

    Attributes:
        station_lines: dict mapping station name to the list of line names it serves.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    def set_station_lines(self, station_name, lines):
        """Record the lines served by a station.

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, number):
        """Ensure a station number exists as a node of the graph."""
        self._adj.setdefault(number, [])

    def add_edge(self, edge):
        """Add a directed edge to the graph.

        Args:
            edge: The Edge instance to add.
        """
        self._adj.setdefault(edge.source, []).append(edge)
        self._adj.setdefault(edge.dest, [])
        self._edge_count += 1

    def adjacent(self, number):
        """Return the list of outgoing edges of a station number."""
        return self._adj.get(number, [])

    def vertices(self):
        """Return the list of all station numbers in the graph."""
        return list(self._adj.keys())

    def has_vertex(self, number):
        """Return True if the station number is a node of the graph."""
        return number in self._adj

    def edges(self):
        """Yield every edge of the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of directed edges in the graph."""
        return self._edge_count


@dataclass
class Station:
    """A subway station with its identifier and served lines."""

    name: str
    number: str
    lines: list = field(default_factory=list)

    @property
    def is_transfer(self):
        """A station is a transfer station when it serves more than one line."""
        return len(self.lines) > 1


@dataclass
class Line:
    """A subway line with its ordered station names."""

    name: str
    station_names: list = field(default_factory=list)

    @property
    def station_count(self):
        """Number of stations on the line."""
        return len(self.station_names)
