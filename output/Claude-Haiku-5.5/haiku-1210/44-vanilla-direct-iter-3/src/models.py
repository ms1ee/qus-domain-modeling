"""Core graph data structures: weighted undirected edges and graph."""


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: inter-station distance in meters.
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path search (equal to distance)."""
        return self.distance

    def other(self, node):
        """Return the endpoint of this edge that is not `node`."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError("node %r is not an endpoint of this edge" % (node,))

    def __repr__(self):
        return "Edge(%r, %r, %r, %r)" % (self.source, self.dest, self.distance, self.line)


class Graph:
    """Weighted undirected graph with adjacency lists.

    Nodes are station numbers assigned by the caller. The graph also keeps
    `station_lines`, a mapping from station name to the list of line names
    serving that station (used for transfer detection).
    """

    def __init__(self):
        self._adjacency = {}   # node -> list[Edge]
        self._edges = []       # list[Edge], each undirected edge stored once
        self.station_lines = {}  # station name -> list[str]

    # ----- nodes -----
    def add_node(self, node):
        """Add a node if it does not exist yet."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adjacency)

    def num_nodes(self):
        """Return the number of nodes."""
        return len(self._adjacency)

    # ----- edges -----
    def add_edge(self, edge):
        """Add an undirected edge, creating missing endpoint nodes."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed (station %r)" % (edge.source,))
        if edge.distance <= 0:
            raise ValueError("edge distance must be positive, got %r" % (edge.distance,))
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, node):
        """Return the list of edges incident to `node` (do not modify)."""
        return self._adjacency.get(node, [])

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def num_edges(self):
        """Return the number of undirected edges."""
        return len(self._edges)

    def find_edges(self, u, v):
        """Return all edges directly connecting nodes u and v."""
        return [e for e in self._adjacency.get(u, []) if e.other(u) == v]

    # ----- station line information -----
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (stored as a copy)."""
        self.station_lines[station_name] = [str(line) for line in lines]

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))
