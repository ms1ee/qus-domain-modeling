"""Core graph data structures for the subway network.

Station identifiers (numbers) are assigned by the caller (see network.py);
the Graph itself only deals with numbers plus a name -> lines mapping.
"""


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: Station number where the connection starts.
        dest: Station number where the connection ends.
        weight: Edge weight, equal to the actual distance in meters.
        line: Name of the subway line this connection belongs to.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self):
        """Distance in meters (alias of weight)."""
        return self.weight

    @distance.setter
    def distance(self, value):
        self.weight = value

    def __repr__(self):
        return (f"Edge(source={self.source!r}, dest={self.dest!r}, "
                f"distance={self.weight!r}, line={self.line!r})")


class Graph:
    """Weighted directed graph with adjacency lists.

    Each connection is stored only in the direction it was added, so a
    connection is usable only in its listed direction.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}  # vertex (station number) -> list[Edge]
        self.station_lines = {}  # station name -> list[str]

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Ensure a vertex exists in the graph."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if the vertex is present in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices (station numbers)."""
        return list(self._adj.keys())

    def vertex_count(self):
        """Return the number of vertices."""
        return len(self._adj)

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adjacent(self, vertex):
        """Return the list of outgoing edges of a vertex."""
        return self._adj.get(vertex, [])

    def get_edge(self, source, dest):
        """Return the first edge from source to dest, or None."""
        for edge in self._adj.get(source, []):
            if edge.dest == dest:
                return edge
        return None

    def edges(self):
        """Yield every edge in the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    def edge_count(self):
        """Return the total number of directed edges."""
        return sum(len(edge_list) for edge_list in self._adj.values())

    # ----- station line affiliations ----------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines a station belongs to."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines a station belongs to (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def __len__(self):
        return self.vertex_count()
