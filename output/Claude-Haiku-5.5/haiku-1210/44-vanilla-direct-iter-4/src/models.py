"""Graph data structures used to model the subway network.

Station identifiers (numbers) are assigned by the caller (see
``subway_network.SubwayNetwork``); ``Graph`` only stores them. Station line
membership is stored by station *name*, as provided by the dataset.
"""


class Edge:
    """A connection between two stations on a single subway line.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: actual inter-station distance in meters.
        line: name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """Edge weight used by shortest-path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self) -> str:
        return (f"Edge(source={self.source!r}, dest={self.dest!r}, "
                f"distance={self.distance!r}, line={self.line!r})")


class Graph:
    """Weighted undirected graph of subway stations.

    Every undirected connection is stored as two directed ``Edge`` objects,
    one in each endpoint's adjacency list, so that traversal is simple.

    Attributes:
        adj: adjacency lists, ``dict[station number, list[Edge]]``.
        station_lines: dict mapping station name -> list of line names.
        number_to_name: dict mapping station number -> station name.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}
        self.number_to_name = {}
        self._edges = []

    # ------------------------------------------------------------------
    # Vertex management
    # ------------------------------------------------------------------
    def add_vertex(self, number, name=None):
        """Register a station number (and optionally its name)."""
        if number not in self.adj:
            self.adj[number] = []
        if name is not None:
            self.number_to_name[number] = name

    def vertices(self):
        """Return the list of station numbers in the graph."""
        return list(self.adj.keys())

    @property
    def num_vertices(self) -> int:
        return len(self.adj)

    @property
    def num_edges(self) -> int:
        return len(self._edges)

    # ------------------------------------------------------------------
    # Station line information
    # ------------------------------------------------------------------
    def set_station_lines(self, station_name, lines):
        """Replace the list of lines serving a station (duplicates removed, order kept)."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_station_line(self, station_name, line):
        """Add one line to a station's line list if it is not already present."""
        lines = self.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    def rename_station(self, old_name, new_name):
        """Move line information from an old station name to a new one."""
        if old_name in self.station_lines:
            self.station_lines[new_name] = self.station_lines.pop(old_name)
        if old_name != new_name:
            self.station_lines.setdefault(new_name, [])

    def lines_at(self, number):
        """Return the sorted list of lines serving a station number.

        A line is considered to serve a station if the station's name is listed
        with that line, or if an incident connection belongs to that line.
        """
        name = self.number_to_name.get(number)
        lines = list(self.station_lines.get(name, [])) if name is not None else []
        for edge in self.adj.get(number, []):
            if edge.line not in lines:
                lines.append(edge.line)
        return sorted(lines)

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def has_edge(self, a, b, line=None) -> bool:
        """Return True if a connection between a and b exists (optionally on a given line)."""
        for edge in self.adj.get(a, []):
            if edge.dest == b and (line is None or edge.line == line):
                return True
        return False

    def add_edge(self, edge) -> bool:
        """Add an undirected connection. Returns False if an identical connection already exists."""
        if edge.source == edge.dest:
            raise ValueError("Self-loops are not allowed in the subway graph")
        if self.has_edge(edge.source, edge.dest, edge.line):
            return False
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)
        self.adj[edge.dest].append(Edge(edge.dest, edge.source, edge.distance, edge.line))
        self._edges.append(edge)
        return True

    def neighbors(self, number):
        """Return the directed edges leaving the given station."""
        return self.adj.get(number, [])

    def edges(self):
        """Return each undirected connection exactly once."""
        return list(self._edges)

    def update_edge_distance(self, a, b, line, distance) -> bool:
        """Update the distance of the connection a-b on a line (both directions).

        Returns False if no such connection exists.
        """
        found = False
        for edge in self.adj.get(a, []):
            if edge.dest == b and edge.line == line:
                edge.distance = distance
                found = True
        for edge in self.adj.get(b, []):
            if edge.dest == a and edge.line == line:
                edge.distance = distance
        return found
