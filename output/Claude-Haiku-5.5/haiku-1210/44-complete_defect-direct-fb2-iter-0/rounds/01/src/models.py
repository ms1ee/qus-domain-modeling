"""Graph data structures used to model the subway network.

Station numbers (integers) are assigned by the caller; the Graph only stores
adjacency information keyed by those numbers.
"""


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual inter-station distance in meters.
        line: name of the subway line the edge belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance)."""
        return self.distance

    @weight.setter
    def weight(self, value):
        self.distance = value

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: if ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge]
        self._edges = []        # every undirected edge exactly once
        self.station_lines = {}  # station name -> list[str]

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Ensure ``vertex`` exists in the graph (possibly isolated)."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is present in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return the list of vertex (station number) identifiers."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """Store the list of lines serving ``station_name``."""
        self.station_lines[station_name] = list(lines)

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge to the graph.

        Raises:
            ValueError: if the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed in the subway graph")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return a tuple of edges incident to ``vertex``."""
        return tuple(self._adj.get(vertex, ()))

    def edges_between(self, u, v):
        """Return all edges connecting ``u`` and ``v`` (may be several lines)."""
        return [e for e in self._adj.get(u, ()) if e.other(u) == v]

    @property
    def edges(self):
        """Return a list of all undirected edges (each listed once)."""
        return list(self._edges)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)
