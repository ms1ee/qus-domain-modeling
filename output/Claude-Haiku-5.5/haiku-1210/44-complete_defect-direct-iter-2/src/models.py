"""Graph data structures used to model the subway network.

Station numbers (integers) are assigned by the caller (see network.py);
the Graph only manages vertices, edges and the station-to-line affiliation.
"""


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: station number where the edge starts.
        dest: station number where the edge ends.
        distance: track distance in meters.
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals the distance)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Every undirected connection is stored twice: once oriented from source to
    dest and once oriented from dest to source, so traversal code can always
    read ``edge.dest`` as the neighbour.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge] leaving that station
        self._edge_count = 0    # number of undirected edges
        self.station_lines = {}  # station name -> list of line names

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, v):
        """Add a vertex (station number) if it is not already present."""
        if v not in self._adj:
            self._adj[v] = []

    def has_vertex(self, v):
        """Return True if the vertex exists."""
        return v in self._adj

    def vertices(self):
        """Return the list of all vertex numbers."""
        return list(self._adj.keys())

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adj)

    def edge_count(self):
        """Return the number of undirected edges."""
        return self._edge_count

    def set_station_lines(self, station_name, lines):
        """Record the line affiliation of a station (by name)."""
        self.station_lines[station_name] = list(lines)

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge between edge.source and edge.dest."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )
        self._edge_count += 1

    def adjacent(self, v):
        """Return the edges leaving vertex v, oriented from v.

        Returns an empty list for unknown vertices.
        """
        return self._adj.get(v, [])

    def set_distance(self, u, v, distance, line=None):
        """Update the distance of the connection between u and v.

        Args:
            u, v: station numbers.
            distance: new distance in meters.
            line: if given, only connections on this line are updated.

        Returns:
            int: number of connections updated (0 if none exist).
        """
        count = 0
        for edge in self._adj.get(u, []):
            if edge.dest == v and (line is None or edge.line == line):
                edge.distance = distance
                count += 1
        for edge in self._adj.get(v, []):
            if edge.dest == u and (line is None or edge.line == line):
                edge.distance = distance
        return count
