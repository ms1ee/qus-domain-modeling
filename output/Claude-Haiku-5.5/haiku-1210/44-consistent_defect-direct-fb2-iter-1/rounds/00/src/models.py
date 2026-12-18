"""Graph data structures used to model the subway network.

The graph is a weighted directed graph. Every connection is stored as an
Edge that can only be traversed in its listed direction (source -> dest).
Station numbers are assigned by the caller (see network.SubwayNetwork).
"""


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Distance between the stations in meters.
        line: Name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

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
        return (
            f"Edge(source={self.source!r}, dest={self.dest!r}, "
            f"distance={self.distance!r}, line={self.line!r})"
        )


class Graph:
    """Weighted directed graph with adjacency lists.

    Also keeps the line affiliation of every station name in ``station_lines``.
    """

    def __init__(self):
        self._adj = {}  # station number -> list[Edge]
        self.station_lines = {}  # station name -> list[str]

    # ------------------------------------------------------------------ vertices
    def add_vertex(self, vertex):
        """Ensure the vertex exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return the list of all vertices (station numbers)."""
        return list(self._adj.keys())

    def num_vertices(self):
        """Return the number of vertices."""
        return len(self._adj)

    # --------------------------------------------------------------------- edges
    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if necessary.

        Raises:
            TypeError: If ``edge`` is not an Edge instance.
            ValueError: If the edge has a negative weight.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        if edge.weight < 0:
            raise ValueError("Edge weight (distance) must not be negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adjacent(self, vertex):
        """Return the outgoing edges of a vertex (empty if unknown)."""
        return self._adj.get(vertex, ())

    def edges(self):
        """Iterate over every edge of the graph."""
        for edge_list in self._adj.values():
            yield from edge_list

    def num_edges(self):
        """Return the total number of directed edges."""
        return sum(len(edge_list) for edge_list in self._adj.values())

    def find_edges(self, source, dest, line=None):
        """Return the edges from ``source`` to ``dest`` (optionally on ``line``)."""
        return [
            edge
            for edge in self._adj.get(source, ())
            if edge.dest == dest and (line is None or edge.line == line)
        ]

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of matching edges.

        Returns:
            int: Number of edges updated.
        """
        matches = self.find_edges(source, dest, line)
        for edge in matches:
            edge.distance = distance
        return len(matches)

    def remove_edges(self, source, dest, line=None):
        """Remove matching edges from the graph.

        Returns:
            int: Number of edges removed.
        """
        matches = self.find_edges(source, dest, line)
        if matches:
            self._adj[source] = [
                edge for edge in self._adj[source] if edge not in matches
            ]
        return len(matches)

    # ----------------------------------------------------------- station lines
    def set_station_lines(self, station_name, lines):
        """Set the line affiliation of a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(str(line) for line in lines))

    def get_station_lines(self, station_name):
        """Return a copy of the lines a station belongs to."""
        return list(self.station_lines.get(station_name, []))
