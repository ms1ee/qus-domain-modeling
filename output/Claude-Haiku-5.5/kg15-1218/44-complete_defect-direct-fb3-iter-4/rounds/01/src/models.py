"""Graph data structures used to model the subway network.

Station numbers (vertices) are assigned by the caller; the Graph only stores
them. Edges are undirected and carry a distance (weight, in meters) and the
name of the subway line they belong to.
"""


class Edge:
    """An undirected weighted edge between two station numbers."""

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        """Create an edge.

        Args:
            source: Station number of one endpoint.
            dest: Station number of the other endpoint.
            distance: Distance between the stations in meters (non-negative).
            line: Name of the subway line the edge belongs to.

        Raises:
            ValueError: For self-loops or negative distances.
        """
        if source == dest:
            raise ValueError("self-loop edges are not allowed")
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """A weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}   # vertex -> list[Edge]
        self._edges = []       # all edges, in insertion order
        self.station_lines = {}  # station name -> list[str]

    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary.

        Raises:
            TypeError: If ``edge`` is not an Edge instance.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station (duplicates removed, order kept)."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def neighbors(self, vertex):
        """Return the incident edges of ``vertex`` (read-only view, do not mutate)."""
        return self._adjacency.get(vertex, ())

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adjacency)

    def edges(self):
        """Return a list of all edges."""
        return list(self._edges)

    @property
    def vertex_count(self):
        """Number of vertices."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of edges."""
        return len(self._edges)

    def clear(self):
        """Remove all vertices, edges and station line information."""
        self._adjacency.clear()
        self._edges.clear()
        self.station_lines.clear()
