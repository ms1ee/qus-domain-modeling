"""Core graph data structures: Edge and the weighted undirected Graph.

Station numbers (integers) are assigned by the caller (see network.py);
the Graph itself only manages nodes and edges.
"""


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual distance between the stations in meters.
        line: name of the subway line the connection belongs to.
        weight: edge weight used by shortest path search (equals distance).
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("an edge cannot connect a station to itself")
        if distance < 0:
            raise ValueError("edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used in shortest-path computation (meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge that is not `vertex`."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return (
            f"Edge({self.source}, {self.dest}, distance={self.distance}, "
            f"line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        adj: dict mapping station number -> list of incident Edge objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Ensure a vertex (station number) exists in the graph."""
        if vertex not in self.adj:
            self.adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self.adj

    def vertices(self):
        """Return the list of vertices (station numbers)."""
        return list(self.adj.keys())

    def set_station_lines(self, station_name, lines):
        """Record the subway lines passing through a station.

        Duplicate line names are removed while preserving order.
        """
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge):
        """Add an undirected edge; it is registered in both endpoints' lists."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        self.adj[edge.dest].append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to `vertex` (empty if unknown)."""
        return self.adj.get(vertex, [])

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self.adj)

    def num_edges(self):
        """Return the number of undirected edges."""
        return sum(len(edges) for edges in self.adj.values()) // 2
