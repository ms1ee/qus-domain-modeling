"""Core graph data structures for the subway network.

The graph is a weighted undirected graph. Vertices are station numbers
(integers assigned by the caller, e.g. ``SubwayNetwork``); edges carry the
inter-station distance (used as weight) and the subway line they belong to.
"""


class Edge:
    """An undirected, weighted connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance between the stations in meters.
        weight: Dijkstra weight; equal to ``distance``.
        line: Name of the subway line this connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.weight = distance
        self.line = line

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def set_distance(self, distance):
        """Update the distance (and therefore the weight) of this edge."""
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.distance = distance
        self.weight = distance

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        adj: Adjacency lists, ``dict[station number, list[Edge]]``.
        station_lines: ``dict[station name, list[str]]`` with the lines each station serves.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}
        self._edges = []

    def set_station_lines(self, station_name, lines):
        """Set the list of lines served by a station."""
        self.station_lines[station_name] = list(lines)

    def add_vertex(self, vertex):
        """Ensure ``vertex`` exists in the graph."""
        self.adj.setdefault(vertex, [])

    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self.adj[edge.dest].append(edge)
        self._edges.append(edge)

    def neighbors(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return list(self.adj.get(vertex, []))

    def vertices(self):
        """Return all vertex identifiers."""
        return list(self.adj.keys())

    def edges(self):
        """Return all edges added to the graph (each undirected edge once)."""
        return list(self._edges)

    def find_edges(self, u, v):
        """Return all edges directly connecting vertices ``u`` and ``v``."""
        return [edge for edge in self.adj.get(u, []) if edge.other(u) == v]

    @property
    def num_vertices(self):
        return len(self.adj)

    @property
    def num_edges(self):
        return len(self._edges)
