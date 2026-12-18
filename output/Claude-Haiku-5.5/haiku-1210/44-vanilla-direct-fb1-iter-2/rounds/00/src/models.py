"""Core graph data structures: the weighted undirected Edge and the Graph container.

Station numbers are assigned by the caller (see network.SubwayNetwork); Graph only
manages vertices, edges and the per-station line information keyed by station name.
"""


class Edge:
    """A weighted, undirected connection between two stations.

    source and dest are station numbers. ``distance`` (meters) is the edge weight,
    and ``line`` is the subway line operating this segment.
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

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}      # station number -> list[Edge]
        self.station_lines = {}   # station name -> list[str]

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adjacency.keys())

    def adj(self, vertex):
        """Return the list of edges incident to ``vertex`` (empty if unknown)."""
        return self._adjacency.get(vertex, [])

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge; it is registered in both endpoints' adjacency lists."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not supported")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)

    def remove_edge(self, edge):
        """Remove an edge from both endpoints' adjacency lists."""
        self._adjacency[edge.source].remove(edge)
        self._adjacency[edge.dest].remove(edge)

    def edges(self):
        """Return every edge exactly once."""
        result = []
        for vertex, incident in self._adjacency.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    def find_edge(self, u, v, line=None):
        """Return an edge between u and v (optionally on a given line), or None."""
        for edge in self.adj(u):
            if edge.other(u) == v and (line is None or edge.line == line):
                return edge
        return None

    # ----- station line information ---------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) line list of a station."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name):
        """Return a copy of the line list of a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- statistics -------------------------------------------------------
    @property
    def vertex_count(self):
        return len(self._adjacency)

    @property
    def edge_count(self):
        return len(self.edges())
