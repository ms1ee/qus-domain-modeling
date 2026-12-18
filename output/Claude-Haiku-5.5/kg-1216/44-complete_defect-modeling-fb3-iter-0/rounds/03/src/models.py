"""Graph data structures used to model the subway network.

Station identifiers in the graph are integers assigned by the caller
(see network.SubwayNetwork). The Graph itself only stores adjacency lists.
"""


class Edge:
    """A weighted connection between two stations, belonging to one subway line.

    Attributes:
        source: station number where the edge starts.
        dest: station number where the edge ends.
        distance: actual distance in meters (also used as the edge weight).
        line: name of the subway line that the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("Edge distance must be a number of meters")
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equal to distance in meters)."""
        return self.distance

    def reversed(self):
        """Return the same connection seen from the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source!r} -> {self.dest!r}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        adjacency: dict mapping station number -> list of Edge leaving that station.
        station_lines: dict mapping station name -> list of line names serving it.
    """

    def __init__(self):
        self.adjacency = {}
        self.station_lines = {}

    def set_station_lines(self, station_name, lines):
        """Set the list of subway lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex):
        """Add a station number as a vertex if it is not already present."""
        self.adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the station number is part of the graph."""
        return vertex in self.adjacency

    def vertices(self):
        """Return the list of all station numbers in the graph."""
        return list(self.adjacency.keys())

    def neighbors(self, vertex):
        """Return the list of edges leaving the given station number."""
        return self.adjacency.get(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists)."""
        if edge.source == edge.dest:
            raise ValueError("A station cannot be connected to itself")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge.reversed())

    def edge_count(self):
        """Return the number of undirected edges in the graph."""
        return sum(len(edges) for edges in self.adjacency.values()) // 2
