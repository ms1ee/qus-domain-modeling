"""Graph data structures for the subway network.

Station numbers (vertices) are assigned by the caller. The graph stores
directed, weighted edges; each edge carries the line it belongs to.
"""


class Edge:
    """A directed, weighted connection between two stations.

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
    """Weighted directed graph with adjacency lists.

    Attributes:
        graph: dict mapping station number -> list of outgoing Edge objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.graph = {}
        self.station_lines = {}
        self._edge_count = 0

    def add_vertex(self, v):
        """Ensure vertex v exists in the adjacency structure."""
        if v not in self.graph:
            self.graph[v] = []

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (keyed by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.graph[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, v):
        """Return the outgoing edges of vertex v (empty list if unknown)."""
        return self.graph.get(v, [])

    def has_vertex(self, v):
        return v in self.graph

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self.graph.keys())

    def edges(self):
        """Iterate over all edges in the graph."""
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
