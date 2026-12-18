"""Graph data structures for the subway network.

Station numbers (vertices) are assigned by the caller. Connections are stored
as directed edges (``graph``), and a symmetric neighbour list (``neighbors``)
is maintained so that path search can travel along a connection in either
direction, as required for the bidirectional subway network.
"""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: station number of the origin.
        dest: station number of the destination.
        distance: actual distance in meters (also used as the edge weight).
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge({self.source!r}->{self.dest!r}, "
            f"{self.distance}m, line={self.line!r})"
        )


class Graph:
    """Weighted graph with adjacency lists.

    Attributes:
        graph: dict mapping station number -> list of Edge objects as added
               (directed form).
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.graph = {}
        self.station_lines = {}
        self._sym = {}
        self._edge_count = 0

    def add_vertex(self, v):
        """Ensure vertex v exists in the adjacency structures."""
        if v not in self.graph:
            self.graph[v] = []
        if v not in self._sym:
            self._sym[v] = []

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def _add_symmetric(self, src, dst, distance, line):
        """Add a traversable connection from src to dst unless it already exists."""
        bucket = self._sym[src]
        for existing in bucket:
            if existing.dest == dst and existing.line == line and existing.distance == distance:
                return
        bucket.append(Edge(src, dst, distance, line))

    def add_edge(self, edge):
        """Add a connection; it can be travelled in both directions for search."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.graph[edge.source].append(edge)
        self._add_symmetric(edge.source, edge.dest, edge.distance, edge.line)
        self._add_symmetric(edge.dest, edge.source, edge.distance, edge.line)
        self._edge_count += 1

    def adjacent(self, v):
        """Return the edges as listed in the data, leaving vertex v."""
        return self.graph.get(v, [])

    def neighbors(self, v):
        """Return all edges that can be travelled from v (both directions).

        Each returned Edge is oriented so that its source is v.
        """
        return self._sym.get(v, [])

    def has_vertex(self, v):
        return v in self.graph

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self.graph.keys())

    def edges(self):
        """Iterate over all edges in the graph (as added)."""
        for adj in self.graph.values():
            yield from adj

    def lines_of(self, station_name):
        """Return a copy of the list of lines serving a station name."""
        return list(self.station_lines.get(station_name, []))

    @property
    def num_vertices(self):
        return len(self.graph)

    @property
    def num_edges(self):
        return self._edge_count
