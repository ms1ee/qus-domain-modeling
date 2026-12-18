"""Core graph data structures used by the subway network.

``Graph`` is an undirected weighted graph whose vertices are station numbers
(assigned by the caller) and whose edges are ``Edge`` objects. Each edge is
shared by the adjacency lists of both of its endpoints, so updating its
distance is immediately visible from either side.
"""


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def other_end(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return (f"Edge(source={self.source}, dest={self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Undirected weighted graph with adjacency lists and station line metadata.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            serving that station (an interchange station has several lines).
    """

    def __init__(self):
        self._adjacency = {}
        self._edges = []
        self.station_lines = {}

    # ----- vertex management -------------------------------------------
    def add_vertex(self, vertex):
        """Ensure ``vertex`` (a station number) exists in the graph."""
        if vertex not in self._adjacency:
            self._adjacency[vertex] = []

    def has_vertex(self, vertex):
        """Return True if ``vertex`` exists in the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertices (station numbers)."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name, lines):
        """Replace the list of lines serving ``station_name``."""
        unique = list(dict.fromkeys(lines))
        self.station_lines[station_name] = unique

    # ----- edge management ---------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary.

        Raises:
            TypeError: If ``edge`` is not an ``Edge`` instance.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def remove_edge(self, edge):
        """Remove ``edge`` from the graph. Raises ValueError if it is absent."""
        self._edges.remove(edge)
        self._adjacency[edge.source].remove(edge)
        if edge.dest != edge.source:
            self._adjacency[edge.dest].remove(edge)

    def adjacent(self, vertex):
        """Return the edges incident to ``vertex`` (treat the result as read-only)."""
        return self._adjacency.get(vertex, [])

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def find_edges(self, a, b, line=None):
        """Return all edges joining stations ``a`` and ``b``.

        Args:
            a: First station number.
            b: Second station number.
            line: Optional line name restricting the search.
        """
        result = []
        for edge in self._adjacency.get(a, []):
            if {edge.source, edge.dest} == {a, b} and (line is None or edge.line == line):
                if edge not in result:
                    result.append(edge)
        return result

    # ----- statistics ---------------------------------------------------
    @property
    def node_count(self):
        """Number of vertices (stations)."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges (connections)."""
        return len(self._edges)
