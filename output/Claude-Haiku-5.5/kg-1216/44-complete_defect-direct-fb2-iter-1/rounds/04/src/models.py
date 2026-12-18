"""Graph data structures for the subway network.

Stations are identified by integer numbers assigned by the caller (see
network.SubwayNetwork). The Graph stores an undirected weighted adjacency
list where each Edge is shared by both of its endpoints.
"""


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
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

    def other_end(self, vertex):
        """Return the endpoint opposite to vertex."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge(source={self.source}, dest={self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- vertex management -----

    def add_vertex(self, vertex):
        """Add a vertex (station number) if it is not already present."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adj.keys())

    def vertex_count(self):
        """Return the number of vertices (V)."""
        return len(self._adj)

    # ----- edge management -----

    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoints.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def remove_edge(self, edge):
        """Remove an edge (matched by identity) from the graph."""
        self._edges = [e for e in self._edges if e is not edge]
        for vertex in (edge.source, edge.dest):
            if vertex in self._adj:
                self._adj[vertex] = [e for e in self._adj[vertex] if e is not edge]

    def adj(self, vertex):
        """Return a copy of the list of edges incident to vertex."""
        return list(self._adj.get(vertex, []))

    def edges(self):
        """Return a list of all edges, each appearing once."""
        return list(self._edges)

    def edge_count(self):
        """Return the number of edges (E)."""
        return len(self._edges)

    # ----- station line information -----

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))
