"""Core graph data structures: weighted undirected graph and edges.

Station numbers (integers) identify vertices. The caller is responsible for
assigning numbers; the Graph only stores adjacency and per-station line data,
which is keyed by station name for convenience.
"""


class Edge:
    """An undirected weighted edge between two station numbers.

    Attributes:
        source: number of the first station.
        dest: number of the second station.
        weight: edge weight, equal to the inter-station distance in meters.
        line: name of the subway line this segment belongs to.
    """

    __slots__ = ("source", "dest", "weight", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("an edge must connect two different stations")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("edge distance must be numeric")
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Alias of ``weight`` (distance in meters)."""
        return self.weight

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.weight}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self._edges = []
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_node(self, vertex):
        """Add a vertex if it does not already exist."""
        self._adj.setdefault(vertex, [])

    def has_node(self, vertex):
        """Return True if the vertex exists."""
        return vertex in self._adj

    def nodes(self):
        """Return a sorted list of vertex numbers."""
        return sorted(self._adj)

    def V(self):
        """Number of vertices."""
        return len(self._adj)

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoints."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def E(self):
        """Number of undirected edges."""
        return len(self._edges)

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return all edges in insertion order."""
        return list(self._edges)

    def find_edges(self, a, b):
        """Return all edges joining vertices ``a`` and ``b``."""
        return [edge for edge in self._adj.get(a, []) if edge.other(a) == b]

    def set_edge_weight(self, edge, distance):
        """Update the weight (distance in meters) of an existing edge."""
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("edge distance must be numeric")
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        edge.weight = distance

    # ----- station line data ---------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Store the list of lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the line list for a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- analysis -------------------------------------------------------
    def connected_components(self):
        """Return a list of sets, each containing the vertices of one component."""
        seen = set()
        components = []
        for start in self._adj:
            if start in seen:
                continue
            seen.add(start)
            component = {start}
            stack = [start]
            while stack:
                vertex = stack.pop()
                for edge in self._adj[vertex]:
                    neighbour = edge.other(vertex)
                    if neighbour not in seen:
                        seen.add(neighbour)
                        component.add(neighbour)
                        stack.append(neighbour)
            components.append(component)
        return components
