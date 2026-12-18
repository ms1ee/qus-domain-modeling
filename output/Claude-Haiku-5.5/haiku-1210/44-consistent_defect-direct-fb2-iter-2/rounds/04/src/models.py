"""Graph data structures used to model the subway network."""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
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
        """Edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph (adjacency lists) keyed by station numbers.

    add_edge stores the connection in both directions, so a link can be
    traversed either way. Exact duplicates are not stored twice.
    Station numbers are assigned by the caller (see network.SubwayNetwork).

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}          # station number -> list[Edge]
        self._edge_count = 0
        self.station_lines = {}  # station name -> list[str]

    # ------------------------------------------------------------------ vertices
    def add_vertex(self, vertex):
        """Ensure a station number exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex) -> bool:
        return vertex in self._adj

    def vertices(self) -> list:
        """Return all station numbers in insertion order."""
        return list(self._adj.keys())

    # --------------------------------------------------------------------- edges
    def _add_directed(self, edge: Edge) -> bool:
        """Append an edge to its source's adjacency list unless an identical one exists."""
        bucket = self._adj.setdefault(edge.source, [])
        for existing in bucket:
            if (existing.dest == edge.dest and existing.line == edge.line
                    and existing.distance == edge.distance):
                return False
        bucket.append(edge)
        self._edge_count += 1
        return True

    def add_edge(self, edge: Edge):
        """Add a connection usable in both directions."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._add_directed(edge)
        self._add_directed(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def adjacent(self, vertex) -> list:
        """Return the outgoing edges of a station number."""
        return self._adj.get(vertex, [])

    def find_edges(self, source, dest) -> list:
        """Return all edges going from source to dest."""
        return [e for e in self._adj.get(source, []) if e.dest == dest]

    def edges(self):
        """Iterate over every stored (directed) edge in the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    # ------------------------------------------------------------- station data
    def set_station_lines(self, station_name, lines):
        """Replace the list of lines serving a station (duplicates removed)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    @property
    def V(self) -> int:
        """Number of vertices."""
        return len(self._adj)

    @property
    def E(self) -> int:
        """Number of stored directed edges."""
        return self._edge_count

    def __len__(self):
        return self.V
