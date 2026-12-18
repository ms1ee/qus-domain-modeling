"""Graph data structures for the subway network.

The network is a weighted graph with adjacency lists. Vertices are station
numbers that are assigned by the caller (see ``subway_network.SubwayNetwork``).
Each connection is an ``Edge``. By default an edge is also registered in the
reverse direction, so the network behaves as an undirected weighted graph
(PRD section 3.2), unless the reverse direction is already explicitly listed.
"""


class Edge:
    """A weighted connection between two stations on one line.

    Attributes:
        source: station number of the origin.
        dest: station number of the destination.
        distance: actual distance in meters.
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge({self.source!r}->{self.dest!r}, "
            f"{self.distance}m, line={self.line!r})"
        )


class Graph:
    """Weighted graph using adjacency lists.

    Attributes:
        station_lines: mapping of station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge] (outgoing)
        self.station_lines = {}  # station name -> list[str]

    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def add_edge(self, edge, bidirectional=True):
        """Add an edge, creating its endpoints if needed.

        Args:
            edge: the ``Edge`` to add.
            bidirectional: if True, the reverse direction (same distance and
                line) is also traversable, unless it was already listed.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)

        existing = self._find(edge.source, edge.dest, edge.line)
        if existing is not None:
            existing.distance = edge.distance
        else:
            self._adj[edge.source].append(edge)

        if bidirectional and edge.source != edge.dest:
            if self._find(edge.dest, edge.source, edge.line) is None:
                self._adj[edge.dest].append(
                    Edge(edge.dest, edge.source, edge.distance, edge.line)
                )

    def _find(self, source, dest, line):
        """Return the existing edge source->dest on ``line`` or None."""
        for e in self._adj.get(source, ()):
            if e.dest == dest and e.line == line:
                return e
        return None

    def adjacent(self, vertex):
        """Return the outgoing edges of a vertex (do not mutate the result)."""
        return self._adj.get(vertex, ())

    def get_edges(self, source, dest):
        """Return all edges going from ``source`` to ``dest``."""
        return [e for e in self._adj.get(source, ()) if e.dest == dest]

    def edges(self):
        """Iterate over every edge in the graph."""
        for outgoing in self._adj.values():
            for edge in outgoing:
                yield edge

    def vertices(self):
        """Return the list of vertices (station numbers)."""
        return list(self._adj.keys())

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def set_station_lines(self, station_name, lines):
        """Record the line affiliations of a station (by name)."""
        self.station_lines[station_name] = list(lines)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return sum(len(outgoing) for outgoing in self._adj.values())

    def __contains__(self, vertex):
        return vertex in self._adj

    def __repr__(self):
        return f"Graph(vertices={self.num_vertices}, edges={self.num_edges})"
