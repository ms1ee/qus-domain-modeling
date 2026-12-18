"""Core graph data structures for the subway network.

Stations are identified by integer numbers assigned by the caller (see
``network.SubwayNetwork``). The graph is an undirected weighted graph whose
edges carry the physical distance in metres and the line they belong to.
"""


class Edge:
    """An undirected, weighted connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        weight: distance between the stations in metres (same as ``distance``).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Distance of the connection in metres."""
        return self.weight

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: if ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name to the list of line names
            serving that station. Used to detect transfer stations.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``.

        Raises:
            KeyError: if the vertex does not exist.
        """
        return self._adj[vertex]

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    @property
    def num_edges(self):
        """Number of undirected edges in the graph."""
        return len(self._edges)

    def find_edges(self, u, v):
        """Return all edges directly connecting ``u`` and ``v``."""
        if u not in self._adj:
            return []
        return [e for e in self._adj[u] if e.other(u) == v]

    def remove_edge(self, edge):
        """Remove an edge from the graph."""
        self._edges.remove(edge)
        self._adj[edge.source].remove(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].remove(edge)

    # ----- station metadata ----------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))
