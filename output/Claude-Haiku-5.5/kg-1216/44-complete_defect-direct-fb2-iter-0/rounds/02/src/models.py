"""Core graph data structures for the subway network.

Station identifiers (integers) are assigned by the caller (see SubwayNetwork).
The Graph is an undirected weighted graph stored as adjacency lists of Edge
objects. Each Edge's weight is its distance in meters.
"""


class Edge:
    """An undirected weighted edge between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Distance in meters (also available as ``weight``).
        line: Name of the subway line this segment belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance)."""
        return self.distance

    def other(self, v):
        """Return the endpoint opposite to vertex ``v``.

        Raises:
            ValueError: If ``v`` is not an endpoint of this edge.
        """
        if v == self.source:
            return self.dest
        if v == self.dest:
            return self.source
        raise ValueError(f"vertex {v} is not an endpoint of edge {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge]
        self._edges = []        # all edges, in insertion order
        self.station_lines = {}  # station name -> list[str]

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, v):
        """Ensure vertex ``v`` exists in the graph."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if vertex ``v`` exists."""
        return v in self._adj

    def vertices(self):
        """Return a list of all vertex (station number) identifiers."""
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        return len(self._adj)

    @property
    def num_edges(self):
        return len(self._edges)

    # ----- station metadata --------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (stored by station name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, registering both endpoints as vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def remove_edge(self, edge):
        """Remove an edge from the graph.

        Raises:
            ValueError: If the edge is not present.
        """
        if edge not in self._edges:
            raise ValueError("edge not found in graph")
        self._edges.remove(edge)
        self._adj[edge.source].remove(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].remove(edge)

    def adj(self, v):
        """Return the list of edges incident to vertex ``v``."""
        return self._adj.get(v, [])

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def find_edges(self, u, v):
        """Return all edges directly connecting vertices ``u`` and ``v``."""
        return [e for e in self._adj.get(u, []) if e.other(u) == v]
