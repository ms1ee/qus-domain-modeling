"""
Graph data structures used to model the subway network.

The graph is a weighted graph with adjacency lists. Each connection is stored
in both directions, so it can be traversed either way (undirected semantics).
Each Edge carries its distance in meters (used as the weight) and the line it
belongs to. Station numbers are integers assigned by the caller (see
subway_network.SubwayNetwork).
"""


class Edge:
    """A weighted connection between two stations, usable in its stored direction."""

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        """
        Args:
            source: Station number of the origin.
            dest: Station number of the destination.
            distance: Distance in meters (non-negative).
            line: Name of the subway line the connection belongs to.
        """
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (the distance in meters)."""
        return self.distance

    def reverse(self):
        """Return a new Edge pointing in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source!r}->{self.dest!r}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted graph with adjacency lists keyed by station number."""

    def __init__(self):
        self._adj = {}
        # Maps station name -> ordered list of line names serving the station.
        self.station_lines = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, v):
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if the vertex exists in the graph."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """
        Record the lines serving a station (duplicates removed, order kept).

        Args:
            station_name: Official station name.
            lines: Iterable of line names.
        """
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """
        Add a connection. It becomes traversable in both directions.

        A connection already present with the same endpoints and line (in
        either orientation) is not added again.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        if not self.find_edges(edge.source, edge.dest, edge.line):
            self._adj[edge.source].append(edge)
        if not self.find_edges(edge.dest, edge.source, edge.line):
            self._adj[edge.dest].append(edge.reverse())

    def adj(self, v):
        """Return the list of outgoing edges of vertex v."""
        return self._adj.get(v, [])

    def edges(self):
        """Iterate over every stored directed edge (both orientations)."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    def find_edges(self, source, dest, line=None):
        """
        Return the edges from source to dest, optionally restricted to a line.
        """
        return [
            e for e in self._adj.get(source, [])
            if e.dest == dest and (line is None or e.line == line)
        ]

    @property
    def num_vertices(self):
        """Number of vertices (stations)."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of stored directed edges (each connection counts twice)."""
        return sum(len(edges) for edges in self._adj.values())
