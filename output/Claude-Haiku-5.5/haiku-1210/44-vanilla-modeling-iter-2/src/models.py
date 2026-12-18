"""Core graph and domain model classes for the Beijing Subway network."""


class Station:
    """A subway station identified by its official name and graph number."""

    def __init__(self, name, number, lines=None):
        self.name = name
        self.number = number
        self.lines = list(lines) if lines else []

    @property
    def is_transfer_station(self):
        """A station served by more than one line is an interchange station."""
        return len(self.lines) > 1

    def __repr__(self):
        return f"Station(name={self.name!r}, number={self.number!r}, lines={self.lines!r})"


class Line:
    """A subway line with its name, identifier and ordered station names."""

    def __init__(self, name, line_id=None, station_sequence=None):
        self.name = name
        self.line_id = line_id or name
        self.station_sequence = list(station_sequence) if station_sequence else []

    def __repr__(self):
        return f"Line(name={self.name!r}, stations={len(self.station_sequence)})"


class Edge:
    """A weighted, directed half of an undirected connection between two stations.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Distance in meters (also exposed as ``weight``).
        line: Name of the subway line operating this connection.
    """

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by the shortest-path algorithm (meters)."""
        return self.distance

    def __repr__(self):
        return (f"Edge(source={self.source!r}, dest={self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """A weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller. Each undirected connection is
    stored as two Edge objects, one in each endpoint's adjacency list.

    Attributes:
        station_lines: dict mapping station name to the list of line names serving it.
    """

    def __init__(self):
        self._adjacency = {}
        self._edge_count = 0
        self.station_lines = {}

    @property
    def node_count(self):
        """Number of nodes (stations) in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges (connections) in the graph."""
        return self._edge_count

    @property
    def adjacency_list(self):
        """The adjacency dictionary: node number -> list of Edge."""
        return self._adjacency

    def add_node(self, node):
        """Ensure a node exists in the graph."""
        self._adjacency.setdefault(node, [])

    def has_node(self, node):
        """Return True if the node exists."""
        return node in self._adjacency

    def nodes(self):
        """Return the list of node numbers."""
        return list(self._adjacency.keys())

    def adjacent(self, node):
        """Return the outgoing Edge objects of a node (empty list if unknown)."""
        return self._adjacency.get(node, [])

    def add_edge(self, edge):
        """Add an undirected edge (stored in both directions).

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop connections are not allowed")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._adjacency[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1

    def find_edges(self, a, b):
        """Return all edges from node a to node b."""
        return [e for e in self.adjacent(a) if e.dest == b]

    def update_edges(self, a, b, distance, line=None):
        """Update the distance of the connection between a and b in both directions.

        Args:
            a, b: Station numbers.
            distance: New distance in meters.
            line: If given, only connections on this line are updated.

        Returns:
            int: Number of connections updated.
        """
        matched = [e for e in self.find_edges(a, b) if line is None or e.line == line]
        for edge in matched:
            edge.distance = distance
        for edge in self.find_edges(b, a):
            if line is None or edge.line == line:
                edge.distance = distance
        return len(matched)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (replaces any previous value)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station."""
        return list(self.station_lines.get(station_name, []))
