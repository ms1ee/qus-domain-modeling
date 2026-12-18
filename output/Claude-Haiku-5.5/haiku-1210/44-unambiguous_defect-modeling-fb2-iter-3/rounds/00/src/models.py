"""Graph data structures used to model the Beijing Subway network.

The subway network is a weighted undirected graph. Vertices are station
numbers (integers assigned by the caller), edges carry the distance between
two stations in meters (used as the edge weight) and the subway line the
edge belongs to.
"""

from numbers import Real


class Edge:
    """An undirected connection between two stations.

    Attributes:
        source: station number of one endpoint.
        dest: station number of the other endpoint.
        distance: distance in meters.
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("An edge must connect two different stations")
        if not isinstance(distance, Real) or isinstance(distance, bool):
            raise TypeError("Edge distance must be a number of meters")
        if distance < 0:
            raise ValueError("Edge distance must not be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (equal to the distance)."""
        return self.distance

    def other_end(self, station):
        """Return the endpoint opposite to ``station``."""
        if station == self.source:
            return self.dest
        if station == self.dest:
            return self.source
        raise ValueError(f"Station {station} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are assigned by the caller. The graph also keeps a
    mapping from station names to the lines serving them (``station_lines``).
    """

    def __init__(self):
        # station number -> list of (neighbor number, Edge)
        self._adjacency = {}
        # original edges, each undirected edge stored exactly once
        self._edges = []
        # station name -> list of line names
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex (station number) if it is not present yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return the list of all vertices."""
        return list(self._adjacency)

    @property
    def vertex_count(self):
        """Number of vertices in the graph."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected edges in the graph."""
        return len(self._edges)

    # ----- station metadata ----------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) line list of a station."""
        unique = list(dict.fromkeys(lines))
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name):
        """Return a copy of the line list of a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append((edge.dest, edge))
        self._adjacency[edge.dest].append((edge.source, edge))
        self._edges.append(edge)

    def neighbors(self, vertex):
        """Return the list of (neighbor number, Edge) pairs of a vertex."""
        return self._adjacency.get(vertex, [])

    def edges(self):
        """Return a copy of the list of all undirected edges."""
        return list(self._edges)

    def update_edge_distance(self, u, v, distance, line=None):
        """Update the distance of every edge between ``u`` and ``v``.

        If ``line`` is given, only edges of that line are updated.

        Returns:
            The number of edges that were updated.
        """
        if not isinstance(distance, Real) or isinstance(distance, bool) or distance < 0:
            raise ValueError("Distance must be a non-negative number of meters")
        count = 0
        for neighbor, edge in self._adjacency.get(u, []):
            if neighbor == v and (line is None or edge.line == line):
                # Both adjacency lists share the same Edge object.
                edge.distance = distance
                count += 1
        return count
