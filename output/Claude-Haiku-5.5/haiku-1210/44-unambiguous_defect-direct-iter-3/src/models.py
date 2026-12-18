"""Graph data structures used to model the subway network.

Station numbers (vertices) are assigned by the caller; ``Graph`` only deals
with integer node identifiers and keeps a side table mapping station names
to the lines they belong to.
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line the connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equals distance)."""
        return self.distance

    @weight.setter
    def weight(self, value):
        self.distance = value

    def other_end(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """A weighted undirected graph stored as adjacency lists.

    Parallel edges (the same pair of stations served by different lines) are
    allowed.
    """

    def __init__(self):
        self._adjacency = {}
        self._edges = []
        # station name -> list of line names serving that station
        self.station_lines = {}

    def add_node(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def has_node(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def nodes(self):
        """Return a list of all vertices."""
        return list(self._adjacency.keys())

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adjacency.get(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def edges(self):
        """Return a list of all edges, each listed once."""
        return list(self._edges)

    def edges_between(self, u, v):
        """Return all edges joining vertices ``u`` and ``v``."""
        return [edge for edge in self._adjacency.get(u, []) if edge.other_end(u) == v]

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def num_nodes(self):
        """Return the number of vertices."""
        return len(self._adjacency)

    def num_edges(self):
        """Return the number of edges."""
        return len(self._edges)
