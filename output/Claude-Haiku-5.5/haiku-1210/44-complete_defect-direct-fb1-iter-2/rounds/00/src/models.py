"""Graph data structures for the subway network.

Stations are identified by integer numbers assigned by the caller
(see ``subway_network.SubwayNetwork``). The graph itself is an
undirected weighted graph stored as adjacency lists.
"""


class Edge:
    """An undirected, weighted connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this segment belongs to.
        weight: Edge weight used by path algorithms (equal to distance).
    """

    __slots__ = ("source", "dest", "distance", "line", "weight")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line
        self.weight = distance

    def reversed(self):
        """Return a copy of this edge traversed in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Vertices are station numbers. ``station_lines`` maps station names to
    the lines they belong to, which is used for transfer detection.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self._lines = set()
        self.station_lines = {}

    def add_station(self, number):
        """Ensure a vertex exists in the graph."""
        self._adj.setdefault(number, [])

    def set_station_lines(self, station_name, lines):
        """Record the list of lines a station belongs to."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists).

        Args:
            edge: An ``Edge`` instance.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_station(edge.source)
        self.add_station(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.source != edge.dest:
            self._adj[edge.dest].append(edge.reversed())
        self._edges.append(edge)
        self._lines.add(edge.line)

    def adjacent(self, vertex):
        """Return the list of edges leaving ``vertex``."""
        return self._adj.get(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adj)

    def edges(self):
        """Return a list of all unique edges that were added."""
        return list(self._edges)

    def lines(self):
        """Return the set of line names present on edges."""
        return set(self._lines)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)
