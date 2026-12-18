"""Graph data structures for the subway network.

The network is a weighted directed graph. Vertices are station numbers that
are assigned by the caller (see ``subway_network.SubwayNetwork``). Each
connection is an ``Edge`` that can only be traversed in its listed direction.
"""


class Edge:
    """A directed, weighted connection between two stations on one line.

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
    """Weighted directed graph using adjacency lists.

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

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if needed."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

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
