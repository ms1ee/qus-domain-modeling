"""Graph data structures for the subway network.

Stations are identified by integer station numbers which are assigned by the
caller (see ``data_manager.SubwayNetwork``). The graph is an undirected,
weighted graph whose weight is the physical distance in meters.
"""


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        weight: Distance between the endpoints in meters (equal to distance).
        line: Name of the subway line this connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return (
            f"Edge({self.source}, {self.dest}, distance={self.weight}, "
            f"line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names
            the station belongs to.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex (station number) if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj)

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        if edge.weight < 0:
            raise ValueError("Edge weight (distance) must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return a list of all edges (each undirected edge listed once)."""
        return list(self._edges)

    def edge_count(self):
        """Return the number of undirected edges."""
        return len(self._edges)

    # ----- station metadata --------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines a station belongs to."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines a station belongs to."""
        return list(self.station_lines.get(station_name, []))
