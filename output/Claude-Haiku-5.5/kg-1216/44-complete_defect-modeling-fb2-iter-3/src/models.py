"""Graph data model for the Beijing Subway network.

Stations are graph nodes identified by station numbers (assigned by the
caller, e.g. the DataManager). Connections are stored as weighted edges in an
adjacency list. Because the network is undirected, every connection is stored
twice: once in the adjacency list of each endpoint.
"""


class Edge:
    """A weighted connection between two stations.

    Attributes:
        source: Station number where the edge starts.
        dest: Station number where the edge ends.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line that serves this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (equals distance)."""
        return self.distance

    def reversed(self):
        """Return a copy of this edge pointing in the opposite direction."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return (
            f"Edge({self.source!r}, {self.dest!r}, "
            f"{self.distance!r}, {self.line!r})"
        )


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are supplied by the caller. Nodes referenced by edges are
    created automatically, so a graph can be built from edges alone.

    Attributes:
        adjacency: dict mapping station number -> list of outgoing Edge objects.
        station_to_number: dict mapping station name -> station number (optional).
        number_to_station: dict mapping station number -> station name (optional).
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self.adjacency = {}
        self.station_to_number = {}
        self.number_to_station = {}
        self.station_lines = {}
        self._edge_count = 0

    # ------------------------------------------------------------------
    # Node management
    # ------------------------------------------------------------------
    def add_station(self, station_name, station_number):
        """Register a station name with a caller-assigned number.

        Raises:
            ValueError: If the name or number is already bound to a different station.
        """
        existing_number = self.station_to_number.get(station_name)
        if existing_number is not None and existing_number != station_number:
            raise ValueError(f"station '{station_name}' already registered")
        existing_name = self.number_to_station.get(station_number)
        if existing_name is not None and existing_name != station_name:
            raise ValueError(f"station number '{station_number}' already in use")

        self.station_to_number[station_name] = station_number
        self.number_to_station[station_number] = station_name
        self.adjacency.setdefault(station_number, [])
        self.station_lines.setdefault(station_name, [])

    def add_node(self, station_number):
        """Ensure a node exists in the adjacency structure."""
        self.adjacency.setdefault(station_number, [])

    def has_station(self, station_name):
        """Return True if a station with this name is registered."""
        return station_name in self.station_to_number

    def set_station_lines(self, station_name, lines):
        """Set the list of lines that serve a station (duplicates removed)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))
        self.station_to_number.setdefault(station_name, None)

    def get_station_lines(self, station_name):
        """Return a copy of the line list for a station."""
        return list(self.station_lines.get(station_name, []))

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists).

        Endpoint nodes are created on demand.

        Raises:
            ValueError: If the edge is a self-loop or has a negative distance.
        """
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        if edge.distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency[edge.source].append(edge)
        self.adjacency[edge.dest].append(edge.reversed())
        self._edge_count += 1

    def neighbors(self, number):
        """Return the outgoing edges of a station number (empty list if unknown)."""
        return self.adjacency.get(number, [])

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all registered station names in registration order."""
        return [name for name, number in self.station_to_number.items() if number is not None]

    def station_numbers(self):
        """Return all station numbers in registration order."""
        return list(self.adjacency.keys())

    def node_count(self):
        """Return the number of stations (nodes)."""
        return len(self.adjacency)

    def edge_count(self):
        """Return the number of undirected connections (edges)."""
        return self._edge_count

    def all_lines(self):
        """Return the sorted set of line names used by edges."""
        lines = set()
        for edges in self.adjacency.values():
            for edge in edges:
                lines.add(edge.line)
        return sorted(lines)

    def undirected_edges(self):
        """Yield each undirected connection exactly once."""
        for edges in self.adjacency.values():
            for edge in edges:
                if edge.source < edge.dest:
                    yield edge
