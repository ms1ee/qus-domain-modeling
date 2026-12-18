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

    Attributes:
        adjacency: dict mapping station number -> list of outgoing Edge objects.
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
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
        """Register a station with a caller-assigned number.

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

    def has_station(self, station_name):
        """Return True if a station with this name exists in the graph."""
        return station_name in self.station_to_number

    def set_station_lines(self, station_name, lines):
        """Set the list of lines that serve a station (duplicates removed)."""
        if station_name not in self.station_lines:
            raise KeyError(f"unknown station '{station_name}'")
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name):
        """Return a copy of the line list for a station."""
        return list(self.station_lines.get(station_name, []))

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists).

        Raises:
            KeyError: If either endpoint is not a registered station number.
            ValueError: If the edge is a self-loop or has a non-positive distance.
        """
        if edge.source not in self.adjacency or edge.dest not in self.adjacency:
            raise KeyError(f"edge endpoint not registered: {edge.source}, {edge.dest}")
        if edge.source == edge.dest:
            raise ValueError("self-loop edges are not allowed")
        if edge.distance <= 0:
            raise ValueError("edge distance must be positive")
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
        """Return all station names in registration order."""
        return list(self.station_to_number.keys())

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
