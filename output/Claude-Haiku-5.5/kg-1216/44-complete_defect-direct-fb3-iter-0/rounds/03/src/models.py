"""Core graph data structures for the subway network.

Station numbers are plain integers assigned by the caller (see ``network.py``).
The graph is an undirected weighted graph stored as adjacency lists.
"""


class Edge:
    """A weighted connection between two stations on a subway line.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Physical distance between the stations in meters.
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
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def reversed(self):
        """Return a copy of this edge oriented from ``dest`` to ``source``."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return (f"Edge(source={self.source!r}, dest={self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """Undirected weighted graph with adjacency lists.

    Each undirected edge is stored twice: once oriented from source to dest and
    once oriented from dest to source, so that ``edges_from`` always returns
    edges whose ``source`` is the queried vertex.

    Attributes:
        station_lines: Mapping of station name to the list of line names that
            serve the station (transfer stations have more than one line).
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex (station number) if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def add_edge(self, edge):
        """Add an undirected edge to the graph, creating missing vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def edges_from(self, vertex):
        """Return the list of edges leaving ``vertex`` (oriented from it)."""
        return self._adj.get(vertex, [])

    def vertices(self):
        """Return a list of all vertex numbers."""
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of undirected edges in the graph."""
        return self._edge_count

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return the list of lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))
