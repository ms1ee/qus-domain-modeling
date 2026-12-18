"""Graph data structures used to model the subway network.

The graph is a weighted directed graph. Each ``Edge`` is usable only in the
direction in which it was added. Station numbers (vertices) are assigned by
the caller, not by the graph itself.
"""


class Edge:
    """A weighted, directed connection between two stations.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: physical distance between the stations in meters.
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (the distance in meters)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"
        )


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        station_lines: mapping from station name to the list of line names
            serving that station.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    def add_vertex(self, v):
        """Ensure that vertex ``v`` exists in the graph."""
        self._adj.setdefault(v, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adj(self, v):
        """Return the outgoing edges of vertex ``v`` (empty list if unknown)."""
        return self._adj.get(v, [])

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adj.keys())

    def edges(self):
        """Iterate over all edges in the graph."""
        for edges in self._adj.values():
            for edge in edges:
                yield edge

    def has_vertex(self, v):
        """Return True if vertex ``v`` is present."""
        return v in self._adj

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of directed edges in the graph."""
        return sum(len(edges) for edges in self._adj.values())
