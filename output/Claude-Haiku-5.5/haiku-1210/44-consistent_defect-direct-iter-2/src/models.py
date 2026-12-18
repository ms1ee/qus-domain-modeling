"""Graph data structures for the subway network.

Station numbers (integers) are assigned by the caller (see ``network.py``);
``Graph`` only stores numbers and edges. The graph is a weighted *directed*
graph: an edge can only be traversed in the direction it was declared.
"""


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Distance in meters (this is the edge weight).
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Register a vertex (station number) if it is not present yet."""
        self._adj.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge, registering both endpoints."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adjacent(self, vertex):
        """Return the outgoing edges of ``vertex``."""
        return self._adj.get(vertex, [])

    def has_vertex(self, vertex):
        """Return True if ``vertex`` is part of the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj)

    def edges(self):
        """Iterate over all edges."""
        for edge_list in self._adj.values():
            yield from edge_list

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    def num_edges(self):
        """Return the number of directed edges."""
        return sum(len(edge_list) for edge_list in self._adj.values())

    def find_edges(self, source, dest, line=None):
        """Return the edges from ``source`` to ``dest`` (optionally on ``line``)."""
        return [
            edge
            for edge in self._adj.get(source, [])
            if edge.dest == dest and (line is None or edge.line == line)
        ]

    def remove_edges(self, source, dest, line=None):
        """Remove matching edges and return how many were removed."""
        if source not in self._adj:
            return 0
        before = len(self._adj[source])
        self._adj[source] = [
            edge
            for edge in self._adj[source]
            if not (edge.dest == dest and (line is None or edge.line == line))
        ]
        return before - len(self._adj[source])
