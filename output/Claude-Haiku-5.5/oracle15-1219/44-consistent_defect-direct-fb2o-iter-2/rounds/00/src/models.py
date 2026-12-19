"""Graph data structures for the subway network.

The network is a weighted directed graph. Vertices are integer station numbers
(assigned by the caller, see subway_network.SubwayNetwork); each Edge is usable
only in its listed direction.
"""


class Edge:
    """A directed, weighted connection between two stations on one line.

    Attributes:
        source: station number of the origin.
        dest: station number of the destination.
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
        """Edge weight used by shortest-path algorithms (equal to distance)."""
        return self.distance

    @weight.setter
    def weight(self, value):
        self.distance = value

    def __repr__(self):
        return (f"Edge(source={self.source}, dest={self.dest}, "
                f"distance={self.distance}, line={self.line!r})")


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Station numbers are assigned by the caller. The graph additionally keeps
    `station_lines`, mapping a station name to the list of lines serving it.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex (station number) if it is not already present."""
        if vertex not in self._adj:
            self._adj[vertex] = []

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def V(self):
        """Number of vertices."""
        return len(self._adj)

    def E(self):
        """Number of directed edges."""
        return sum(len(edges) for edges in self._adj.values())

    # ----- station line information ---------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station (by name)."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines.get(station_name, []))

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adj(self, vertex):
        """Return the outgoing edges of a vertex (empty list if unknown)."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Iterate over all directed edges."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    def find_edges(self, source, dest, line=None):
        """Return the edges from source to dest, optionally restricted to a line."""
        return [e for e in self._adj.get(source, [])
                if e.dest == dest and (line is None or e.line == line)]

    def update_edge_distance(self, source, dest, distance, line=None):
        """Update the distance of matching edges. Returns the number updated."""
        count = 0
        for edge in self.find_edges(source, dest, line):
            edge.distance = distance
            count += 1
        return count

    def remove_edge(self, source, dest, line=None):
        """Remove matching edges. Returns the number removed."""
        if source not in self._adj:
            return 0
        before = len(self._adj[source])
        self._adj[source] = [e for e in self._adj[source]
                             if not (e.dest == dest and (line is None or e.line == line))]
        return before - len(self._adj[source])
