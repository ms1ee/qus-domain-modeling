"""Graph data structures used to model the subway network.

The graph is a weighted undirected graph. Vertices are station numbers
(assigned by the caller, e.g. ``SubwayNetwork``); each vertex maps to a list of
incident ``Edge`` objects.
"""


class Edge:
    """An undirected, weighted connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: actual track distance in meters.
        line: name of the subway line the connection belongs to.

    ``weight`` is an alias of ``distance`` (the base weight for path search).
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

    @weight.setter
    def weight(self, value):
        self.distance = value

    def other(self, vertex):
        """Return the endpoint of this edge that is not ``vertex``.

        Raises:
            ValueError: if ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex!r} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names serving it.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ------------------------------------------------------------------ vertices
    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    @property
    def num_vertices(self):
        """Number of vertices in the graph."""
        return len(self._adj)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def rename_station(self, old_name, new_name):
        """Rename a station key in ``station_lines``."""
        if old_name in self.station_lines:
            self.station_lines[new_name] = self.station_lines.pop(old_name)

    # --------------------------------------------------------------------- edges
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if needed."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return the list of edges incident to ``vertex`` (do not mutate)."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return a list of all edges (each undirected edge listed once)."""
        return list(self._edges)

    @property
    def num_edges(self):
        """Number of undirected edges."""
        return len(self._edges)

    def edges_between(self, u, v):
        """Return all edges connecting vertices ``u`` and ``v``."""
        return [e for e in self.adjacent(u) if e.other(u) == v and u != v]

    # ---------------------------------------------------------------- analysis
    def connected_components(self):
        """Return a list of sets, one per connected component."""
        seen = set()
        components = []
        for start in self._adj:
            if start in seen:
                continue
            component = set()
            stack = [start]
            seen.add(start)
            while stack:
                vertex = stack.pop()
                component.add(vertex)
                for edge in self._adj[vertex]:
                    neighbour = edge.other(vertex)
                    if neighbour not in seen:
                        seen.add(neighbour)
                        stack.append(neighbour)
            components.append(component)
        return components
