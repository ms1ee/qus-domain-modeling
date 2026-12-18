"""Graph data structures used to model the subway network.

The graph is a weighted directed graph. Station numbers (vertices) are
assigned by the caller; the graph itself only stores adjacency lists and
the mapping from station names to the lines they belong to.
"""


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Physical distance in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            that serve the station.
    """

    def __init__(self):
        self._adjacency = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex (station number) if it is not already present."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if necessary.

        Args:
            edge: An ``Edge`` instance.

        Raises:
            TypeError: If ``edge`` is not an ``Edge``.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)

    def adjacent(self, vertex):
        """Return the list of outgoing edges of ``vertex``.

        Raises:
            KeyError: If the vertex does not exist.
        """
        if vertex not in self._adjacency:
            raise KeyError(f"Unknown vertex: {vertex!r}")
        return self._adjacency[vertex]

    def edges(self):
        """Yield every edge in the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adjacency)

    @property
    def num_edges(self):
        """Number of directed edges in the graph."""
        return sum(len(edge_list) for edge_list in self._adjacency.values())
