"""Core graph data structures: weighted undirected graph with station numbers."""
import sys


def _unique(items):
    """Return the items with duplicates removed while preserving order."""
    return list(dict.fromkeys(items))


class Edge:
    """An undirected weighted connection between two station numbers.

    Attributes:
        source: number of the first station.
        dest: number of the second station.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        distance = float(distance)
        if distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest path algorithms (meters)."""
        return self.distance

    def other(self, vertex):
        """Return the endpoint opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of {self!r}")

    def __repr__(self):
        return f"Edge({self.source}, {self.dest}, {self.distance:.0f}m, {self.line!r})"


class Graph:
    """Weighted undirected graph whose vertices are station numbers.

    Station numbers are assigned by the caller (see ``subway_network``); the
    graph only keeps the name/number mapping and the adjacency lists.

    Attributes:
        station_lines: dict mapping station name to the list of line names it is on.
    """

    def __init__(self):
        self._adjacency = {}        # number -> list[Edge]
        self._edges = []            # every undirected edge exactly once
        self._station_numbers = {}  # name -> number
        self._station_names = {}    # number -> name
        self.station_lines = {}     # name -> list[str]

    # ------------------------------------------------------------------
    # Vertex management
    # ------------------------------------------------------------------
    def add_station(self, station_name, number):
        """Register a station name under a station number."""
        existing_number = self._station_numbers.get(station_name)
        if existing_number is not None and existing_number != number:
            raise ValueError(f"Station '{station_name}' already has number {existing_number}")
        existing_name = self._station_names.get(number)
        if existing_name is not None and existing_name != station_name:
            raise ValueError(f"Number {number} already belongs to '{existing_name}'")
        self._station_numbers[station_name] = number
        self._station_names[number] = station_name
        self._adjacency.setdefault(number, [])
        self.station_lines.setdefault(station_name, [])

    def set_station_lines(self, station_name, lines):
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = _unique(str(line) for line in lines)

    def has_node(self, number):
        """True if the station number exists in the graph."""
        return number in self._adjacency

    def get_station_number(self, station_name):
        """Return the number of a station name, or None if unknown."""
        return self._station_numbers.get(station_name)

    def get_station_name(self, number):
        """Return the name of a station number, or None if unknown."""
        return self._station_names.get(number)

    def station_names(self):
        """Return all registered station names in registration order."""
        return list(self._station_numbers)

    def nodes(self):
        """Return all station numbers."""
        return list(self._adjacency)

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge (it is visible from both endpoints)."""
        if edge.source == edge.dest:
            raise ValueError("Self-loops are not allowed in the subway graph")
        self._adjacency.setdefault(edge.source, []).append(edge)
        self._adjacency.setdefault(edge.dest, []).append(edge)
        self._edges.append(edge)

    def neighbors(self, number):
        """Return the incident edges of a station (treat as read-only)."""
        return self._adjacency.get(number, [])

    def edges(self):
        """Return a copy of the list of all edges."""
        return list(self._edges)

    def find_edges(self, a, b):
        """Return every edge joining station numbers ``a`` and ``b``."""
        return [e for e in self._edges if {e.source, e.dest} == {a, b}]

    def remove_edges_between(self, a, b, line=None):
        """Remove edges joining ``a`` and ``b`` (optionally only on ``line``).

        Returns:
            the number of removed edges.
        """
        def matches(edge):
            same_pair = {edge.source, edge.dest} == {a, b}
            return same_pair and (line is None or edge.line == line)

        removed = [e for e in self._edges if matches(e)]
        if not removed:
            return 0
        self._edges = [e for e in self._edges if not matches(e)]
        for vertex in (a, b):
            if vertex in self._adjacency:
                self._adjacency[vertex] = [e for e in self._adjacency[vertex] if not matches(e)]
        return len(removed)

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @property
    def node_count(self):
        """Number of stations (vertices)."""
        return len(self._adjacency)

    @property
    def edge_count(self):
        """Number of undirected connections (edges)."""
        return len(self._edges)

    def estimate_memory_mb(self):
        """Rough estimate of the memory used by the graph structure in MB."""
        total = sys.getsizeof(self._adjacency)
        total += sum(sys.getsizeof(lst) for lst in self._adjacency.values())
        total += sum(sys.getsizeof(edge) for edge in self._edges)
        return total / (1024.0 * 1024.0)
