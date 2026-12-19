"""Graph data structures used to model the Beijing Subway network.

Station numbers are assigned by the caller (see ``network.SubwayNetwork``);
the Graph only stores adjacency information and station-to-line metadata.

Each connection listed in the dataset can be travelled in both directions
(subway lines are operated in both directions). ``Graph.add_edge`` therefore
inserts the edge and its reverse, without creating duplicates when the data
already lists both directions.
"""


class Edge:
    """A weighted connection between two stations on one line.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise TypeError("Edge distance must be a number of meters")
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path-finding (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return (
            f"Edge({self.source!r}->{self.dest!r}, "
            f"{self.distance} m, line={self.line!r})"
        )


class Graph:
    """Weighted graph stored as adjacency lists (connections usable both ways).

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_keys = set()
        self.station_lines = {}

    def add_node(self, node):
        """Add a node (station number) if it does not exist yet."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists in the graph."""
        return node in self._adjacency

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a connection usable in both directions.

        The edge and its reverse are stored as directed adjacency entries.
        Duplicate (source, dest, line) entries are ignored.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._insert_directed(edge)
        self._insert_directed(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def _insert_directed(self, edge):
        key = (edge.source, edge.dest, edge.line)
        if key in self._edge_keys:
            return
        self._edge_keys.add(key)
        self._adjacency[edge.source].append(edge)

    def adj(self, node):
        """Return the list of outgoing edges of ``node`` (empty if unknown)."""
        return self._adjacency.get(node, [])

    def nodes(self):
        """Return the list of all node identifiers."""
        return list(self._adjacency.keys())

    def edges(self):
        """Iterate over all directed edge entries of the graph."""
        for edge_list in self._adjacency.values():
            yield from edge_list

    @property
    def num_vertices(self):
        """Number of nodes (stations)."""
        return len(self._adjacency)

    @property
    def num_edges(self):
        """Number of directed edge entries."""
        return sum(len(edge_list) for edge_list in self._adjacency.values())
