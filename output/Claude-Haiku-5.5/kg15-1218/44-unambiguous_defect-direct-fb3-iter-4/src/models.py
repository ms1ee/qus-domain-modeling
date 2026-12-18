"""Graph data structures for the subway network.

The graph is a weighted, undirected graph. Vertices are integer station
numbers that are assigned by the caller (see ``network.SubwayNetwork``).
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line this segment belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}-{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names it
            belongs to (transfer stations have more than one line).
    """

    def __init__(self):
        self._adj = {}          # vertex -> list[Edge]
        self._edges = []        # all edges, each stored once
        self.station_lines = {}  # station name -> list[str]

    def add_vertex(self, vertex):
        """Add a vertex if it is not already present."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def __contains__(self, vertex):
        return vertex in self._adj

    def set_station_lines(self, station_name, lines):
        """Set the line affiliation of a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the line list of a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return a copy of the list of edges incident to ``vertex``."""
        return list(self._adj.get(vertex, []))

    def find_edges(self, a, b):
        """Return all edges connecting vertices ``a`` and ``b``."""
        return [edge for edge in self._adj.get(a, []) if edge.other(a) == b]

    def vertices(self):
        """Return the list of vertices."""
        return list(self._adj.keys())

    def edges(self):
        """Return the list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    def num_vertices(self):
        return len(self._adj)

    def num_edges(self):
        return len(self._edges)
