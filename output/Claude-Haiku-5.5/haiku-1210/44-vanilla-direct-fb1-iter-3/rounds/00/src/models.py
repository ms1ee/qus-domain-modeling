"""Graph data model for the Beijing Subway network.

Stations are vertices identified by integer station numbers (assigned by the caller).
Edges are weighted undirected connections between two stations; the weight is the
inter-station distance in meters. Each station may belong to several lines, so
transfer stations are simply vertices whose incident edges belong to different lines.
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        weight: distance in meters (equal to the distance).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Alias of ``weight`` (distance in meters)."""
        return self.weight

    @distance.setter
    def distance(self, value):
        self.weight = value

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}      # station number -> list[Edge]
        self._edges = []          # all edges, each stored once
        self.station_lines = {}   # station name -> list[str]

    # ----- vertices -----
    def add_vertex(self, vertex):
        """Add a vertex (station number) if it is not already present."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        return vertex in self._adjacency

    def vertices(self):
        """Return the list of all station numbers."""
        return list(self._adjacency.keys())

    def num_vertices(self):
        return len(self._adjacency)

    def set_station_lines(self, station_name, lines):
        """Record the lines a station belongs to."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        return list(self.station_lines.get(station_name, []))

    # ----- edges -----
    def add_edge(self, edge):
        """Add an undirected edge; it is visible from both endpoints."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        if edge.weight < 0:
            raise ValueError("edge distance must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        try:
            return self._adjacency[vertex]
        except KeyError:
            raise KeyError(f"unknown vertex {vertex}") from None

    def edges(self):
        """Return a copy of the list of all edges (each undirected edge once)."""
        return list(self._edges)

    def num_edges(self):
        return len(self._edges)

    def find_edges(self, u, v):
        """Return all edges directly connecting vertices ``u`` and ``v``."""
        return [e for e in self.adj(u) if e.other(u) == v]
