"""
Core graph data structures for the Beijing Subway network.

The network is a weighted undirected graph. Stations are vertices identified
by integer numbers (assigned by the caller, see data_loader.build_graph), and
each track segment between two adjacent stations is an Edge carrying its
distance in meters and the subway line it belongs to.
"""


class Edge:
    """A track segment between two adjacent stations."""

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source      # station number
        self.dest = dest          # station number
        self.distance = distance  # meters
        self.line = line          # line name

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph with station metadata.

    Attributes:
        adj: adjacency lists, station number -> list[Edge]
        edges: list of all Edge objects
        station_lines: station name -> list of line names serving it
        station_to_number: station name -> station number
        number_to_station: station number -> station name
    """

    def __init__(self):
        self.adj = {}
        self.edges = []
        self.station_lines = {}
        self.station_to_number = {}
        self.number_to_station = {}

    def add_vertex(self, vertex):
        """Ensure a vertex exists in the adjacency structure."""
        self.adj.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (replaces previous value)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge between its two endpoints."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self.adj[edge.dest].append(edge)
        self.edges.append(edge)

    def neighbors(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self.adj.get(vertex, [])

    def lines_of(self, station_name):
        """Return a copy of the line list for a station name."""
        return list(self.station_lines.get(station_name, []))

    def is_transfer_station(self, station_name):
        """A station served by more than one line is a transfer (interchange) station."""
        return len(self.station_lines.get(station_name, [])) > 1

    def all_lines(self):
        """Return a sorted list of all line names known to the graph."""
        names = set()
        for lines in self.station_lines.values():
            names.update(lines)
        for edge in self.edges:
            names.add(edge.line)
        return sorted(names)

    @property
    def station_count(self):
        """Number of stations (vertices) in the graph."""
        return len(self.adj)

    @property
    def edge_count(self):
        """Number of edges (track segments) in the graph."""
        return len(self.edges)
