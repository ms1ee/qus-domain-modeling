"""Graph data structures for the subway network.

The network is modelled as a weighted undirected graph (adjacency lists).
Adding an edge stores it in both directions, so every connection can be
traversed from either end station. Vertices are station numbers (integers
assigned by the caller); each Edge carries its distance (weight, meters) and
the line it belongs to.
"""


class Edge:
    """A weighted connection between two stations on one line (one traversal direction)."""

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        """Create an edge.

        Args:
            source: Station number of the origin station.
            dest: Station number of the destination station.
            distance: Actual distance in meters (non-negative).
            line: Name of the subway line this connection belongs to.
        """
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Base weight of the edge used by path algorithms (equals distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    add_edge stores the connection in both directions. Duplicate connections
    (same endpoints and line) are stored only once.
    Station numbers are assigned by the caller. The graph also keeps a
    mapping from station name to the list of lines serving that station.
    """

    def __init__(self):
        self._adjacency = {}      # station number -> list[Edge] leaving that station
        self._edges = []          # all directed edges in insertion order
        self._keys = set()        # (source, dest, line) of every stored directed edge
        self.station_lines = {}   # station name -> list[line name]

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Ensure a vertex (station number) exists in the graph."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertices (station numbers)."""
        return list(self._adjacency)

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adjacency)

    # ----- edges ----------------------------------------------------------
    def _store_directed(self, edge):
        key = (edge.source, edge.dest, edge.line)
        if key in self._keys:
            return
        self._keys.add(key)
        self._adjacency[edge.source].append(edge)
        self._edges.append(edge)

    def add_edge(self, edge):
        """Add an undirected connection (stored in both directions)."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._store_directed(edge)
        if edge.source != edge.dest:
            self._store_directed(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adjacent(self, vertex):
        """Return the list of edges leaving the given vertex (do not mutate)."""
        return self._adjacency.get(vertex, [])

    def edges(self):
        """Return a copy of the list of all directed edges."""
        return list(self._edges)

    def edge_count(self):
        """Return the number of directed edges."""
        return len(self._edges)

    def find_edges(self, source, dest):
        """Return all edges going directly from source to dest."""
        return [edge for edge in self._adjacency.get(source, []) if edge.dest == dest]

    # ----- station line information --------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station (by name)."""
        return list(self.station_lines.get(station_name, []))
