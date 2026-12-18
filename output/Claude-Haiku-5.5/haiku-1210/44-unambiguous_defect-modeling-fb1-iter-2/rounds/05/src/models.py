"""Core graph data structures: Edge and Graph."""


class Edge:
    """A weighted, undirected connection between two stations on one line.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line that operates this connection.
    """

    def __init__(self, source, dest, distance, line):
        dist = float(distance)
        if dist != dist or dist < 0:
            raise ValueError(f"edge distance must be a non-negative number, got {distance!r}")
        self.source = source
        self.dest = dest
        self.distance = dist
        self.line = str(line)

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equal to distance)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is not `node`."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"node {node} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph whose vertices are station numbers.

    Station numbers are assigned by the caller (see network.SubwayNetwork).
    The graph also remembers which lines serve each station name.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # station number -> list of incident Edge objects
        self._edge_keys = set()  # (min, max, line) keys used to reject duplicates
        self._edge_count = 0
        self.station_lines = {}

    # ------------------------------------------------------------------ #
    # Sizes and views
    # ------------------------------------------------------------------ #
    @property
    def vertex_count(self):
        return len(self._adj)

    @property
    def edge_count(self):
        return self._edge_count

    @property
    def adjacency_list(self):
        """The raw adjacency dictionary: station number -> list[Edge]."""
        return self._adj

    def vertices(self):
        """Return the list of all vertex (station) numbers."""
        return list(self._adj.keys())

    def has_vertex(self, vertex):
        return vertex in self._adj

    def neighbors(self, vertex):
        """Return the list of edges incident to `vertex`."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Yield every distinct edge exactly once."""
        seen = set()
        for edge_list in self._adj.values():
            for edge in edge_list:
                if id(edge) not in seen:
                    seen.add(id(edge))
                    yield edge

    def find_edges(self, a, b):
        """Return all edges joining vertices a and b (any line)."""
        return [e for e in self._adj.get(a, []) if {e.source, e.dest} == {a, b}]

    # ------------------------------------------------------------------ #
    # Mutation
    # ------------------------------------------------------------------ #
    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (duplicates removed, order kept)."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_edge(self, edge):
        """Add an undirected edge.

        Returns:
            bool: True if the edge was added, False if an identical edge
            (same endpoints and same line) already exists.
        """
        for vertex in (edge.source, edge.dest):
            self.add_vertex(vertex)
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in self._edge_keys:
            return False
        self._edge_keys.add(key)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1
        return True
