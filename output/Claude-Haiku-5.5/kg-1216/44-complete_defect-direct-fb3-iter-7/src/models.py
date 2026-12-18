"""Graph data models for the subway network.

Vertices are station numbers (integers) assigned by the caller. Edges are
undirected and carry a distance (weight in meters) and the line they belong to.
"""


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError(f"Edge distance must be a number, got {distance!r}")
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance!r}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return (f"Edge({self.source!r}, {self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """A weighted undirected graph stored as adjacency lists.

    Station numbers are supplied by the caller. The graph also keeps a mapping
    from station names to the lines serving them (``station_lines``), which is
    used for transfer detection and data validation.
    """

    def __init__(self):
        self._adjacency = {}      # vertex -> list[Edge]
        self._edges = []          # all edges, in insertion order
        self.station_lines = {}   # station name -> list[line name]

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        if vertex not in self._adjacency:
            self._adjacency[vertex] = []

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adjacency.keys())

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adjacency)

    def edge_count(self):
        """Return the number of edges."""
        return len(self._edges)

    # ----- station metadata --------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (duplicates are removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def remove_edge(self, edge):
        """Remove an edge. Returns True if it was present."""
        if edge not in self._edges:
            return False
        self._edges.remove(edge)
        for vertex in {edge.source, edge.dest}:
            adj = self._adjacency.get(vertex, [])
            if edge in adj:
                adj.remove(edge)
        return True

    def adj(self, vertex):
        """Return a copy of the list of edges incident to ``vertex``."""
        return list(self._adjacency.get(vertex, []))

    def neighbors(self, vertex):
        """Return a list of ``(neighbor_vertex, edge)`` pairs for ``vertex``."""
        return [(edge.other(vertex), edge) for edge in self._adjacency.get(vertex, [])]

    def edges(self):
        """Return a list of all edges."""
        return list(self._edges)

    def clear_edges(self):
        """Remove all edges but keep the vertices and station metadata."""
        self._edges = []
        for vertex in self._adjacency:
            self._adjacency[vertex] = []

    def clear(self):
        """Remove every vertex, edge and station metadata."""
        self._adjacency = {}
        self._edges = []
        self.station_lines = {}
