"""Core graph data structures used by the subway network.

Station numbers (integers) are assigned by the caller (see subway_network),
so the Graph only deals with numeric vertex identifiers.
"""


class Edge:
    """An undirected weighted edge between two station numbers on one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def reversed(self):
        """Return the same edge seen from the opposite endpoint."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance} m, line={self.line!r})"


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Attributes:
        adj: dict mapping station number -> list of outgoing Edge objects.
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}

    # ----- vertices -------------------------------------------------------
    def add_node(self, number):
        """Ensure a vertex exists in the graph."""
        self.adj.setdefault(number, [])

    def nodes(self):
        """Return a list of all station numbers in the graph."""
        return list(self.adj.keys())

    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, ordered) list of lines serving a station."""
        unique = []
        for line in lines:
            text = str(line).strip()
            if text and text not in unique:
                unique.append(text)
        self.station_lines[station_name] = unique

    def get_station_lines(self, station_name):
        """Return a copy of the list of lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge. Returns False if an identical edge already exists."""
        if edge.source == edge.dest:
            raise ValueError("self-loops are not allowed")
        if self.get_edge(edge.source, edge.dest, edge.line) is not None:
            return False
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adj[edge.source].append(edge)
        self.adj[edge.dest].append(edge.reversed())
        return True

    def get_edge(self, u, v, line=None):
        """Return the edge between u and v (optionally on a given line), or None."""
        for edge in self.adj.get(u, []):
            if edge.dest == v and (line is None or edge.line == line):
                return edge
        return None

    def neighbors(self, u):
        """Return the list of edges leaving station u."""
        return self.adj.get(u, [])

    def edge_count(self):
        """Return the number of undirected edges."""
        return sum(len(edges) for edges in self.adj.values()) // 2

    def update_edge_distance(self, u, v, distance, line=None):
        """Update the distance of the edge(s) between u and v in both directions.

        Returns:
            int: Number of edges updated (0 if no matching edge exists).
        """
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        count = 0
        for edge in self.adj.get(u, []):
            if edge.dest == v and (line is None or edge.line == line):
                edge.distance = distance
                reverse = self.get_edge(v, u, edge.line)
                if reverse is not None:
                    reverse.distance = distance
                count += 1
        return count
