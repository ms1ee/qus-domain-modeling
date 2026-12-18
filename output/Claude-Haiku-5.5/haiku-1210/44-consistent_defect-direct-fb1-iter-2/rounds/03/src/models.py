"""Core graph data structures for the subway network.

Station identifiers (integers) are assigned by the caller; ``Graph`` only
stores them. The graph is a weighted *directed* graph: an edge can be used
only in the direction it was listed.
"""


class Edge:
    """A directed, weighted connection between two stations on one line.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Physical distance in meters.
        weight: Dijkstra weight of the edge (equal to ``distance``).
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "weight", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = distance
        self.line = line

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Attributes:
        station_lines: Mapping of station name to the list of line names
            serving that station.
    """

    def __init__(self):
        self._adj = {}  # station number -> list[Edge]
        self.station_lines = {}  # station name -> list[str]

    def add_vertex(self, v):
        """Register a station number as a vertex (no-op if it already exists)."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if the station number is part of the graph."""
        return v in self._adj

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adj(self, v):
        """Return the list of outgoing edges of station ``v``."""
        return self._adj.get(v, [])

    def vertices(self):
        """Return a list of all station numbers."""
        return list(self._adj.keys())

    def edges(self):
        """Yield every edge in the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    @property
    def num_vertices(self):
        """Number of stations in the graph."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of directed edges in the graph."""
        return sum(len(edge_list) for edge_list in self._adj.values())
