"""Graph data structures used to model the subway network.

Station numbers (integers) are assigned by the caller (see ``network.SubwayNetwork``).
The graph itself only deals with numbers; human-readable station names are mapped to
lines through ``Graph.station_lines``.

``Graph.add_edge`` models a bidirectional link: it stores the edge in the adjacency
list of its source and a reversed copy in the adjacency list of its destination.
Use ``Graph.add_directed_edge`` for one-way connections.
"""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line this connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """A weighted graph stored as adjacency lists.

    Attributes:
        station_lines: mapping from station name to the list of line names serving it.
    """

    def __init__(self):
        self._adj = {}
        self.station_lines = {}

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, vertex):
        """Register a vertex (station number) if it is not yet present."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex is part of the graph."""
        return vertex in self._adj

    def vertices(self):
        """Return a list of all vertices."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) list of lines serving a station."""
        unique = list(dict.fromkeys(str(line) for line in lines))
        self.station_lines[station_name] = unique

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge):
        """Add a bidirectional connection described by ``edge``.

        The forward edge is stored under ``edge.source`` and a reversed copy under
        ``edge.dest``, so the connection can be traversed in both directions.
        """
        if not isinstance(edge, Edge):
            raise TypeError("add_edge expects an Edge instance")
        self.add_directed_edge(edge)
        if edge.source != edge.dest:
            self._adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))

    def add_directed_edge(self, edge):
        """Add a one-way edge from ``edge.source`` to ``edge.dest`` only."""
        if not isinstance(edge, Edge):
            raise TypeError("add_directed_edge expects an Edge instance")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adj(self, vertex):
        """Return the outgoing edges of a vertex. The returned list must not be mutated."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Iterate over all stored (directed) edge records in the graph."""
        for edge_list in self._adj.values():
            for edge in edge_list:
                yield edge

    def edges_between(self, source, dest):
        """Return all stored edges going from ``source`` to ``dest``."""
        return [edge for edge in self._adj.get(source, []) if edge.dest == dest]

    def has_edge(self, source, dest):
        """Return True if at least one edge goes from ``source`` to ``dest``."""
        return any(edge.dest == dest for edge in self._adj.get(source, []))

    @property
    def vertex_count(self):
        """Number of vertices (stations)."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of stored directed edge records."""
        return sum(len(edge_list) for edge_list in self._adj.values())
