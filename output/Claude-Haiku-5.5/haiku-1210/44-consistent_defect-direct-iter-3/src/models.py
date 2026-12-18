"""Graph data structures for the Beijing Subway network model.

Station numbers (vertices) are assigned by the caller (see subway_network).
Edges are directed: each connection is usable only in its listed direction.
"""
import re


_DIGITS = re.compile(r"(\d+)")


def line_key(name):
    """Return a canonical key for a line name so that 'Line 1', 'line1'
    and '1号线' all map to the same key ('line1').
    """
    compact = re.sub(r"\s+", "", str(name)).lower()
    match = _DIGITS.search(compact)
    if match and ("line" in compact or "号线" in compact):
        return "line" + str(int(match.group(1)))
    return compact


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: station number of the origin.
        dest: station number of the destination.
        distance: actual distance in meters (also exposed as ``weight``).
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
        """Edge weight used by path algorithms (distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance} m, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists and station metadata."""

    def __init__(self):
        self._adj = {}                 # station number -> list[Edge]
        self._number_to_name = {}      # station number -> station name
        self.station_lines = {}        # station name -> list[line name]

    # ----- vertices -------------------------------------------------------
    def register_station(self, number, name):
        """Register a station number together with its name."""
        self._number_to_name[number] = name
        self._adj.setdefault(number, [])

    def add_vertex(self, vertex):
        """Ensure a vertex exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex):
        return vertex in self._adj

    def vertices(self):
        """Return the list of station numbers in the graph."""
        return list(self._adj.keys())

    def vertex_count(self):
        return len(self._adj)

    def name_of(self, number):
        """Return the station name for a station number."""
        return self._number_to_name.get(number, str(number))

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station (duplicates removed, order kept)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def lines_of(self, number):
        """Return the lines serving the station with the given number."""
        name = self._number_to_name.get(number)
        if name is None:
            return []
        return list(self.station_lines.get(name, []))

    # ----- edges ----------------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge, creating its vertices if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)

    def adjacent(self, vertex):
        """Return the outgoing edges of a vertex."""
        return self._adj.get(vertex, [])

    def edges(self):
        """Return all edges of the graph."""
        result = []
        for edge_list in self._adj.values():
            result.extend(edge_list)
        return result

    def edge_count(self):
        return sum(len(edge_list) for edge_list in self._adj.values())
