"""Graph data structures for the subway network.

The graph is a weighted directed graph. Each connection is usable only in
its listed direction. Station numbers (vertices) are assigned by the caller.
"""


class Edge:
    """A directed, weighted connection between two stations on one line.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path search (equal to distance)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge(source={self.source}, dest={self.dest}, "
            f"distance={self.distance}, line={self.line!r})"
        )


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Register a vertex (station number) if it is not present yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station.

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge to the graph.

        Args:
            edge: An Edge instance with a non-negative distance.

        Raises:
            ValueError: If the distance is negative.
        """
        if edge.distance < 0:
            raise ValueError(f"Negative distance is not allowed: {edge!r}")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, vertex):
        """Return the list of outgoing edges of a vertex."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Yield every edge in the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    def find_edges(self, source, dest, line=None):
        """Return the edges from source to dest, optionally filtered by line."""
        return [
            edge
            for edge in self._adj.get(source, [])
            if edge.dest == dest and (line is None or edge.line == line)
        ]

    @property
    def num_vertices(self):
        """Number of vertices."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of directed edges."""
        return self._edge_count
