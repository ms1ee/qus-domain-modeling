"""Graph data model for the subway network.

Stations are identified by integer numbers assigned by the caller (see
``network.SubwayNetwork``). The graph is an undirected weighted graph stored
as adjacency lists; the weight of an edge is its physical distance in meters.
"""


class Edge:
    """An undirected, weighted edge between two station numbers.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also exposed as ``weight``).
        line: Name of the subway line this track segment belongs to.
    """

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance)."""
        return self.distance

    @weight.setter
    def weight(self, value):
        if value < 0:
            raise ValueError("Edge weight must be non-negative")
        self.distance = value

    def other_end(self, vertex):
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Vertices are station numbers. The graph also keeps ``station_lines``, a
    mapping from station name to the list of line names serving that station,
    which is used for transfer detection and reporting.
    """

    def __init__(self):
        self._adj = {}          # vertex -> list[Edge]
        self._edges = []        # all edges, each stored once
        self.station_lines = {}  # station name -> list[str]

    # ----- vertex management -------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------
    def add_edge(self, edge):
        """Insert an undirected edge; both endpoints are added if missing."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def remove_edge(self, edge):
        """Remove an edge previously added with ``add_edge``.

        Raises:
            ValueError: If the edge is not part of the graph.
        """
        if not any(e is edge for e in self._edges):
            raise ValueError("Edge is not part of the graph")
        self._edges = [e for e in self._edges if e is not edge]
        self._adj[edge.source] = [e for e in self._adj[edge.source] if e is not edge]
        if edge.dest != edge.source:
            self._adj[edge.dest] = [e for e in self._adj[edge.dest] if e is not edge]

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return a list of all edges (each undirected edge appears once)."""
        return list(self._edges)

    def num_edges(self):
        """Return the number of undirected edges."""
        return len(self._edges)

    # ----- station line information ------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))
