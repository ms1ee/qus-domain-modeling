"""Graph data structures used to model the subway network.

The graph is an undirected weighted graph. Vertices are station numbers
(integers assigned by the caller, e.g. the network builder); every edge
carries the inter-station distance in metres as its weight, together with
the subway line the segment belongs to.
"""


class Edge:
    """A weighted, undirected connection between two stations."""

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError(f"Edge distance must be non-negative, got {distance}")
        self.source = source      # station number
        self.dest = dest          # station number
        self.distance = distance  # metres
        self.line = line          # line name, e.g. "Line 1"

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in metres)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint of this edge that is opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers are assigned by the caller. The graph also keeps a
    ``station_lines`` mapping from station name to the lines serving it, so
    that transfer (multi-line interchange) stations can be recognised.
    """

    def __init__(self):
        self._adj = {}        # vertex -> list[Edge]
        self._edges = []      # all edges, each stored once
        self.station_lines = {}  # station name -> list[str]

    # ------------------------------------------------------------------
    # Vertex management
    # ------------------------------------------------------------------
    def add_vertex(self, v):
        """Add vertex ``v`` if it does not exist yet."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if vertex ``v`` is in the graph."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adj)

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, v):
        """Return the list of edges incident to vertex ``v`` (do not mutate)."""
        return self._adj.get(v, [])

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def edge_count(self):
        """Return the number of edges."""
        return len(self._edges)

    # ------------------------------------------------------------------
    # Station/line metadata
    # ------------------------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
