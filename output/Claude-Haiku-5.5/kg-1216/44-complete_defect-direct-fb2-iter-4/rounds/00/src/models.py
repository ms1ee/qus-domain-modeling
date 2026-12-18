"""Graph data structures for the subway network.

Station numbers (vertex identifiers) are assigned by the caller, typically
the SubwayNetwork class in network.py. The Graph stores an undirected,
weighted adjacency list where each edge's weight is its distance in meters.
"""


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: inter-station distance in meters.
        line: name of the subway line this segment belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight, which equals the physical distance in meters."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to the given vertex."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Also keeps `station_lines`, a mapping from station name to the list of
    subway lines serving that station (used for transfer detection).
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a vertex if it does not already exist."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return the list of all vertex identifiers."""
        return list(self._adj.keys())

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adj)

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to the vertex (read-only by convention)."""
        return self._adj.get(vertex, [])

    def find_edges(self, a, b):
        """Return all edges directly connecting vertices a and b."""
        return [e for e in self._adj.get(a, []) if e.other(a) == b]

    def edges(self):
        """Return every distinct edge in the graph exactly once."""
        seen = set()
        result = []
        for edge_list in self._adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    result.append(edge)
        return result

    def edge_count(self):
        """Return the number of distinct edges."""
        return len(self.edges())

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))
