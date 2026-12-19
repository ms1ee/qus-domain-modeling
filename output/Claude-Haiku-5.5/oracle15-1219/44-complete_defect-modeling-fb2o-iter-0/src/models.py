"""Core graph data structures for the Beijing Subway network.

Station numbers are assigned by the caller (see subway_network.py). Edges may
reference any integer station numbers; the Graph creates adjacency entries for
endpoints on demand. Station-name registration is optional.
"""


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: Station number of the origin end.
        dest: Station number of the destination end.
        distance: Distance in meters (also available as ``weight``).
        line: Name of the subway line that operates this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def reversed(self):
        """Return the same connection seen from the opposite end."""
        return Edge(self.dest, self.source, self.distance, self.line)

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance:.0f}m, line={self.line!r})"


class Graph:
    """Weighted undirected graph of subway stations.

    Attributes:
        station_to_number: dict mapping station name to station number (optional registry).
        number_to_station: dict mapping station number to station name (optional registry).
        station_lines: dict mapping station name to the list of line names serving it.
        adjacency: dict mapping station number to the list of outgoing Edge objects.
    """

    def __init__(self):
        self.station_to_number = {}
        self.number_to_station = {}
        self.station_lines = {}
        self.adjacency = {}
        self._edge_count = 0

    # ------------------------------------------------------------------ stations
    def add_station(self, station_name, number, lines=None):
        """Register a station name under a caller-assigned number.

        Raises:
            ValueError: If the name or number is already registered.
        """
        if station_name in self.station_to_number:
            raise ValueError(f"Station '{station_name}' already exists")
        if number in self.number_to_station:
            raise ValueError(f"Station number {number} is already in use")
        self.station_to_number[station_name] = number
        self.number_to_station[number] = station_name
        self.adjacency.setdefault(number, [])
        self.station_lines[station_name] = []
        if lines:
            self.set_station_lines(station_name, lines)

    def set_station_lines(self, station_name, lines):
        """Set the lines serving a station (duplicates removed, order preserved)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def has_station(self, station_name):
        """Return True if a station with this name is registered."""
        return station_name in self.station_to_number

    def number_of(self, station_name):
        """Return the number of a station, or None if unknown."""
        return self.station_to_number.get(station_name)

    def name_of(self, number):
        """Return the name of a station number, or None if unknown."""
        return self.number_to_station.get(number)

    def lines_of(self, station_name):
        """Return the list of lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # --------------------------------------------------------------------- edges
    def add_edge(self, edge):
        """Add an undirected edge (stored in both adjacency lists).

        Endpoints that are not yet in the adjacency structure are created
        automatically, so station numbers can be supplied directly.

        Raises:
            ValueError: If the edge is a self-loop.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        self.adjacency.setdefault(edge.source, []).append(edge)
        self.adjacency.setdefault(edge.dest, []).append(edge.reversed())
        self._edge_count += 1

    def neighbors(self, number):
        """Return the outgoing edges of a station number."""
        return self.adjacency.get(number, [])

    def has_edge(self, number_a, number_b, line=None):
        """Return True if a connection exists between the two stations (optionally on a line)."""
        for edge in self.adjacency.get(number_a, []):
            if edge.dest == number_b and (line is None or edge.line == line):
                return True
        return False

    # ---------------------------------------------------------------- statistics
    @property
    def station_count(self):
        """Number of vertices (stations) in the graph."""
        return len(self.adjacency)

    @property
    def edge_count(self):
        """Number of undirected connections."""
        return self._edge_count
