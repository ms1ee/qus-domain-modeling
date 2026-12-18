"""Graph data structures used to model the subway network.

Station identifiers (integers) are assigned by the caller (see network.py);
the Graph itself only manages vertices and weighted edges.
"""


class Edge:
    """A weighted track segment between two stations on a subway line.

    Attributes:
        source: station number where the edge starts.
        dest: station number where the edge ends.
        weight: track distance in meters (equal to the distance).
        line: name of the subway line this segment belongs to.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Alias of weight: the distance in meters."""
        return self.weight

    def reversed(self):
        """Return the same segment traversed in the opposite direction."""
        return Edge(self.dest, self.source, self.weight, self.line)

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.weight!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Every undirected edge is stored as two directed Edge objects, one in each
    endpoint's adjacency list, so that path search can always move forward.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge] (directed views)
        self._edges = []        # each undirected edge once
        self.station_lines = {}  # station name -> list[str]

    def add_vertex(self, v):
        """Ensure vertex v exists in the graph."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if vertex v exists."""
        return v in self._adj

    def add_edge(self, edge):
        """Add an undirected weighted edge between edge.source and edge.dest."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge.reversed())
        self._edges.append(edge)

    def adj(self, v):
        """Return the list of directed edges leaving vertex v."""
        return self._adj.get(v, [])

    def vertices(self):
        """Return the list of all vertex identifiers."""
        return list(self._adj)

    def edges(self):
        """Return the list of all undirected edges (each listed once)."""
        return list(self._edges)

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)

    def set_station_lines(self, station_name, lines):
        """Record the line names a station belongs to."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the line names of a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))
