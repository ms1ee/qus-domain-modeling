"""Graph data structures used to model the subway network.

The network is a weighted *directed* graph: every connection is usable only in
the direction in which it is listed in the dataset. Station numbers (integers)
are assigned by the caller (see subway_network.SubwayNetwork); the Graph itself
only deals with numbers, while station names/lines are kept in ``station_lines``.
"""


class Edge:
    """A directed, weighted connection between two station numbers.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: actual distance in meters.
        line: name of the subway line this connection belongs to.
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
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance!r}, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists."""

    def __init__(self):
        self._adj = {}          # node -> list[Edge] (outgoing edges)
        self._nodes = set()     # all node numbers
        self._edge_count = 0
        # station name -> list of line names serving the station (transfer info)
        self.station_lines = {}

    # ----- node management -------------------------------------------------
    def add_node(self, v):
        """Ensure node ``v`` exists in the graph."""
        self._nodes.add(v)
        self._adj.setdefault(v, [])

    def has_node(self, v) -> bool:
        return v in self._nodes

    def nodes(self) -> list:
        """Return all node numbers in sorted order."""
        return sorted(self._nodes)

    @property
    def num_nodes(self) -> int:
        return len(self._nodes)

    # ----- station metadata ------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station (a station with >1 line is a transfer station)."""
        self.station_lines[station_name] = list(lines)

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge: Edge):
        """Add a directed edge (only in the direction given by ``edge.source -> edge.dest``)."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    def adj(self, v) -> list:
        """Return the list of outgoing edges of node ``v`` (empty if unknown)."""
        return self._adj.get(v, [])

    def edges(self):
        """Iterate over all edges of the graph."""
        for v in sorted(self._adj):
            for edge in self._adj[v]:
                yield edge

    @property
    def num_edges(self) -> int:
        return self._edge_count

    def set_edge_distance(self, source, dest, distance, line=None) -> int:
        """Update the distance of all edges source->dest (optionally restricted to ``line``).

        Returns the number of edges updated.
        """
        if distance < 0:
            raise ValueError("Distance must be non-negative")
        count = 0
        for edge in self._adj.get(source, []):
            if edge.dest == dest and (line is None or edge.line == line):
                edge.distance = distance
                count += 1
        return count
