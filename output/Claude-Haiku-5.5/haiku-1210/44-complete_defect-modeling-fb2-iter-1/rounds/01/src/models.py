"""Core graph data structures used by the subway network.

Station identifiers are integers assigned by the caller (see
``network.SubwayNetwork``); ``Graph`` itself does not assign numbers.
"""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source:   station number where the edge starts
        dest:     station number where the edge ends
        distance: physical distance between the stations in meters
        line:     name of the subway line operating this connection
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path search (equal to the distance in meters)."""
        return self.distance

    def reversed(self):
        """Return a copy of this edge pointing in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return (
            f"Edge({self.source}->{self.dest}, {self.distance:.0f} m, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    ``_adj`` maps a station number to the list of edges leaving that station.
    Every undirected connection is stored twice (once per direction).
    ``station_lines`` maps a station name to the list of lines serving it.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, v):
        """Add a station number as a vertex if it is not already present."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v):
        """Return True if the station number is a vertex of the graph."""
        return v in self._adj

    def vertices(self):
        """Return the list of all station numbers."""
        return list(self._adj)

    @property
    def num_vertices(self):
        return len(self._adj)

    # ----- station line information -----------------------------------------
    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order preserving) lines serving a station."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name):
        """Return a copy of the lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge (both directions are stored)."""
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge.reversed())

    def adj(self, v):
        """Return the edges leaving station number ``v``."""
        return self._adj.get(v, [])

    def find_edges(self, u, v):
        """Return all directed edges from ``u`` to ``v``."""
        return [edge for edge in self._adj.get(u, []) if edge.dest == v]

    def has_edge(self, u, v):
        """Return True if at least one connection exists between ``u`` and ``v``."""
        return bool(self.find_edges(u, v))

    def edges(self):
        """Return each undirected edge once (oriented from lower to higher number)."""
        result = []
        for edge_list in self._adj.values():
            for edge in edge_list:
                if edge.source < edge.dest:
                    result.append(edge)
        return result

    @property
    def num_edges(self):
        return len(self.edges())
