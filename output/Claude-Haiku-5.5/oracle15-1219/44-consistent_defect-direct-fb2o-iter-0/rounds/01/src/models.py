"""Graph data structures for the subway network.

Stations are identified by integer numbers that are assigned by the caller
(see network.SubwayNetwork); the Graph itself does not assign numbers.
The graph is a weighted directed graph: an Edge can only be traversed from
its source station to its destination station.
"""


class Edge:
    """A directed, weighted connection between two station numbers.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Actual distance between the stations in meters.
        line: Name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """The edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        station_lines: Mapping of station name -> list of line names.
    """

    def __init__(self):
        self._adjacency = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Add a station number as a vertex if it is not already present."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the station number is a vertex of the graph."""
        return vertex in self._adjacency

    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if needed.

        Args:
            edge: An Edge instance.

        Raises:
            TypeError: If edge is not an Edge.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)

    def adj(self, vertex):
        """Return the outgoing edges of a vertex (empty list if unknown)."""
        return self._adjacency.get(vertex, [])

    def vertices(self):
        """Return the list of all station numbers in the graph."""
        return list(self._adjacency.keys())

    def edges(self):
        """Yield every edge of the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    @property
    def num_vertices(self):
        """Number of vertices (stations) in the graph."""
        return len(self._adjacency)

    @property
    def num_edges(self):
        """Number of directed edges in the graph."""
        return sum(len(edge_list) for edge_list in self._adjacency.values())

    def set_station_lines(self, station_name, lines):
        """Set the list of lines that serve a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    def update_edge_distance(self, source, dest, distance, line=None):
        """Update the distance of matching directed edges.

        Args:
            source: Source station number.
            dest: Destination station number.
            distance: New distance in meters.
            line: If given, only edges on this line are updated.

        Returns:
            int: Number of edges updated.
        """
        updated = 0
        for edge in self._adjacency.get(source, []):
            if edge.dest == dest and (line is None or edge.line == line):
                edge.distance = distance
                updated += 1
        return updated
