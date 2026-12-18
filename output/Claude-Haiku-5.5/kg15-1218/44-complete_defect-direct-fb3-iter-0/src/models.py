"""Core graph data structures for the subway network.

Station nodes are identified by integer station numbers. The numbers are
assigned by the caller (see subway_network.SubwayNetwork), not by Graph.
"""


class Edge:
    """A weighted connection between two station nodes on a single line.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line that operates this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError(f"Edge distance cannot be negative: {distance}")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def reversed(self):
        """Return a copy of this edge with source and destination swapped."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Each undirected edge is stored as two directed Edge objects, one in the
    adjacency list of each endpoint.

    Attributes:
        station_lines: Mapping of station name -> list of line names it serves.
    """

    def __init__(self):
        self._adjacency = {}   # node -> list[Edge]
        self._edges = []       # forward Edge objects, one per undirected edge
        self.station_lines = {}

    # ----- node management -----
    def add_node(self, node):
        """Add a node if it does not already exist."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node) -> bool:
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self) -> list:
        """Return the list of all node identifiers."""
        return list(self._adjacency.keys())

    def set_station_lines(self, station_name, lines):
        """Set the lines served by a station (duplicates are removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    # ----- edge management -----
    def add_edge(self, edge):
        """Add an undirected edge between edge.source and edge.dest."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge.reversed())
        self._edges.append(edge)

    def adjacent(self, node) -> list:
        """Return the list of Edge objects leaving the given node."""
        return self._adjacency.get(node, [])

    def find_edge(self, u, v, line=None):
        """Return the edge from u to v (optionally on a given line), or None."""
        for edge in self._adjacency.get(u, []):
            if edge.dest == v and (line is None or edge.line == line):
                return edge
        return None

    def update_distance(self, u, v, distance, line=None) -> int:
        """Update the distance of the edge(s) between u and v.

        Args:
            u: First station number.
            v: Second station number.
            distance: New distance in meters.
            line: If given, only edges on this line are updated.

        Returns:
            The number of undirected edges that were updated.
        """
        if distance < 0:
            raise ValueError("Distance cannot be negative")
        updated = 0
        for edge in self._adjacency.get(u, []):
            if edge.dest == v and (line is None or edge.line == line):
                edge.distance = distance
                updated += 1
        for edge in self._adjacency.get(v, []):
            if edge.dest == u and (line is None or edge.line == line):
                edge.distance = distance
        return updated

    def edges(self) -> list:
        """Return the list of undirected edges (one forward Edge per connection)."""
        return list(self._edges)

    def edge_count(self) -> int:
        """Return the number of undirected edges."""
        return len(self._edges)

    def __len__(self):
        return len(self._adjacency)
