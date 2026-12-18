"""
Core graph data structures for the subway network.

Station identifiers (integers) are assigned by the caller (see ``network.py``);
``Graph`` only manages adjacency and per-station line information.
"""


class Edge:
    """A weighted, directed connection between two stations.

    Attributes:
        source: station number of the origin.
        dest: station number of the destination.
        distance: physical distance in meters.
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if not isinstance(distance, (int, float)) or isinstance(distance, bool):
            raise TypeError("edge distance must be a number")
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

    def reversed(self):
        """Return a copy of this edge pointing in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Every undirected connection is stored as two directed ``Edge`` objects,
    one in each endpoint's adjacency list.

    Attributes:
        adj: dict mapping station number -> list of outgoing ``Edge`` objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}
        self._edge_count = 0

    def add_vertex(self, vertex):
        """Ensure a station number exists as a node in the graph."""
        self.adj.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add an undirected connection represented by ``edge``."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        self.adj[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def neighbors(self, vertex):
        """Return the outgoing edges of ``vertex`` (empty list if unknown)."""
        return self.adj.get(vertex, [])

    def has_vertex(self, vertex):
        return vertex in self.adj

    def vertices(self):
        """Return all station numbers in the graph."""
        return list(self.adj.keys())

    @property
    def num_vertices(self):
        return len(self.adj)

    @property
    def num_edges(self):
        """Number of undirected connections added."""
        return self._edge_count

    def __repr__(self):
        return f"Graph(vertices={self.num_vertices}, edges={self.num_edges})"
