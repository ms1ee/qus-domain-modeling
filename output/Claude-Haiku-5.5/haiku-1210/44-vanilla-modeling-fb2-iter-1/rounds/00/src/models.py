"""Core graph and path data models for the subway network."""


class Edge:
    """A weighted, directed half of an undirected subway connection.

    Attributes:
        source: Station number at the start of the edge.
        dest: Station number at the end of the edge.
        distance: Physical distance between the stations in meters.
        line: Name of the subway line that operates the connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("An edge cannot connect a station to itself")
        if distance < 0:
            raise ValueError("Edge distance cannot be negative")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Base weight of the edge (the physical distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance:.0f}m, {self.line!r})"


class Graph:
    """Weighted undirected graph represented by adjacency lists.

    Station numbers are assigned by the caller; the graph only stores them.
    Every undirected connection is stored as two directed Edge objects.

    Attributes:
        adjacency_list: dict mapping station number -> list of outgoing Edge.
        station_lines: dict mapping station name -> list of line names serving it.
    """

    def __init__(self):
        self.adjacency_list = {}
        self.station_lines = {}
        self._edge_count = 0

    @property
    def node_count(self):
        """Number of stations (nodes) in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self):
        """Number of undirected connections (edges) in the graph."""
        return self._edge_count

    def add_node(self, node):
        """Ensure a station number exists as a node in the graph."""
        self.adjacency_list.setdefault(node, [])

    def has_node(self, node):
        """Return True if the station number exists in the graph."""
        return node in self.adjacency_list

    def nodes(self):
        """Return the list of all station numbers."""
        return list(self.adjacency_list.keys())

    def adjacent(self, node):
        """Return the outgoing edges of a station (empty list if unknown)."""
        return self.adjacency_list.get(node, [])

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station, removing duplicates while keeping order."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_edge(self, edge):
        """Add an undirected connection, storing it in both adjacency lists."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edge_count += 1


class Path:
    """A computed route through the subway network.

    Attributes:
        station_numbers: Station numbers along the route, start to end.
        station_sequence: Station names along the route, start to end.
        edges: Edges traversed; edges[i] joins station i and station i + 1.
    """

    def __init__(self, station_numbers, station_sequence, edges):
        if len(station_sequence) != len(station_numbers):
            raise ValueError("Station numbers and names must have the same length")
        if len(edges) != max(len(station_sequence) - 1, 0):
            raise ValueError("Path must contain exactly one edge between consecutive stations")
        self.station_numbers = list(station_numbers)
        self.station_sequence = list(station_sequence)
        self.edges = list(edges)

    @property
    def total_distance_meters(self):
        """Total travelled distance in meters."""
        return sum(edge.distance for edge in self.edges)

    @property
    def transfer_count(self):
        """Number of line changes along the route."""
        return sum(
            1 for i in range(1, len(self.edges))
            if self.edges[i - 1].line != self.edges[i].line
        )

    @property
    def transfer_stations(self):
        """Names of the stations where the route changes line."""
        return [
            self.station_sequence[i] for i in range(1, len(self.edges))
            if self.edges[i - 1].line != self.edges[i].line
        ]

    @property
    def involved_lines(self):
        """Unique line names used by the route, in the order they are first used."""
        return list(dict.fromkeys(edge.line for edge in self.edges))

    def segments(self):
        """Split the route into per-line segments.

        Returns:
            list of (line_name, [station names]) tuples. Consecutive segments
            share their boundary (transfer) station.
        """
        result = []
        if not self.edges:
            return result
        start = 0
        for i in range(1, len(self.edges) + 1):
            if i == len(self.edges) or self.edges[i].line != self.edges[start].line:
                line = self.edges[start].line
                names = self.station_sequence[start:i + 1]
                result.append((line, names))
                start = i
        return result
