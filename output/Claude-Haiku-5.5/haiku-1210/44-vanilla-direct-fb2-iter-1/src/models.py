"""Graph data structures: weighted undirected graph of subway stations."""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual distance in meters (also exposed as ``weight``).
        line: name of the subway line this connection belongs to.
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
        """Edge weight used by shortest-path algorithms (the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge that is opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers (vertices) are assigned by the caller. The graph also keeps
    ``station_lines``, mapping station names to the lines serving them.
    """

    def __init__(self):
        self._adj = {}  # vertex -> list[Edge]
        self._edge_count = 0
        self.station_lines = {}  # station name -> list[line name]

    def add_node(self, vertex):
        """Add a vertex if it does not exist yet."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_node(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges_between(self, u, v):
        """Return all edges directly connecting ``u`` and ``v``."""
        return [edge for edge in self._adj.get(u, []) if edge.other(u) == v]

    def nodes(self):
        """Return a list of all vertices."""
        return list(self._adj)

    def V(self):
        """Number of vertices."""
        return len(self._adj)

    def E(self):
        """Number of edges."""
        return self._edge_count

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
