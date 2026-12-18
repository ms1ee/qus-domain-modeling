"""Graph data structures used to model the subway network.

The graph is a weighted directed graph. Station numbers are assigned by the
caller (see network.SubwayNetwork); the Graph only stores adjacency lists.
"""


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: actual distance in meters.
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
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, line={self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adj = {}
        self._edge_count = 0
        self.station_lines = {}

    def add_vertex(self, station_number):
        """Ensure a vertex (station number) exists in the graph."""
        self._adj.setdefault(station_number, [])

    def has_vertex(self, station_number):
        """Return True if the station number is a vertex of the graph."""
        return station_number in self._adj

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (replaces previous value)."""
        self.station_lines[station_name] = list(lines)

    def add_edge(self, edge):
        """Add a directed edge; the edge is usable only in its listed direction."""
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, station_number):
        """Return the outgoing edges of a station (empty for unknown stations)."""
        return self._adj.get(station_number, ())

    def vertices(self):
        """Return the list of all station numbers."""
        return list(self._adj.keys())

    def edges(self):
        """Yield every edge in the graph."""
        for edge_list in self._adj.values():
            yield from edge_list

    def set_edge_distance(self, source, dest, distance, both_directions=True):
        """Update the distance of the connection(s) between two stations.

        Args:
            source: station number of the first station.
            dest: station number of the second station.
            distance: new distance in meters.
            both_directions: also update the reverse connection(s).

        Returns:
            int: number of edges updated.
        """
        count = 0
        for edge in self._adj.get(source, ()):
            if edge.dest == dest:
                edge.distance = distance
                count += 1
        if both_directions and source != dest:
            for edge in self._adj.get(dest, ()):
                if edge.dest == source:
                    edge.distance = distance
                    count += 1
        return count

    @property
    def num_vertices(self):
        """Number of stations in the graph."""
        return len(self._adj)

    @property
    def num_edges(self):
        """Number of directed edges in the graph."""
        return self._edge_count
