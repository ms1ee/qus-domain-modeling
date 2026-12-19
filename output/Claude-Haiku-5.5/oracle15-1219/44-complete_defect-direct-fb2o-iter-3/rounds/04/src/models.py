"""Graph data structures for the subway network.

Station numbers (integers) are assigned by the caller (see network.py).
Graph is an undirected weighted graph stored as adjacency lists.
"""


class Edge:
    """A weighted connection between two stations on one subway line.

    Attributes:
        source: station number of the start of the edge.
        dest: station number of the end of the edge.
        distance: actual distance between the stations in meters.
        line: name of the subway line the connection belongs to.
        weight: edge weight used by shortest-path algorithms (equals distance).
    """

    __slots__ = ("source", "dest", "distance", "line", "weight")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line
        self.weight = distance

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: mapping from station name to the list of lines serving it.
    """

    def __init__(self):
        self._adjacency = {}
        self.station_lines = {}

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex):
        """Make sure a vertex exists in the graph, even without edges."""
        self._adjacency.setdefault(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists)."""
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self._adjacency.setdefault(edge.source, []).append(edge)
        reverse = Edge(edge.dest, edge.source, edge.distance, edge.line)
        self._adjacency.setdefault(edge.dest, []).append(reverse)

    def adj(self, vertex):
        """Return the list of edges leaving ``vertex``."""
        return self._adjacency.get(vertex, [])

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adjacency)

    def has_vertex(self, vertex):
        return vertex in self._adjacency

    def num_vertices(self):
        return len(self._adjacency)

    def num_edges(self):
        """Return the number of undirected edges."""
        return sum(len(edges) for edges in self._adjacency.values()) // 2
