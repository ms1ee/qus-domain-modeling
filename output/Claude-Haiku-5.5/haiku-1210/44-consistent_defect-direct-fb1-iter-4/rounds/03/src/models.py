"""Graph data structures used to model the subway network.

The network is a weighted *directed* graph: every connection can only be
used in the direction in which it is listed. Station numbers are assigned by
the caller (see network.py); the Graph itself only manages vertices and edges.
"""

from typing import Dict, Iterator, List


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: station number of the origin station.
        dest: station number of the destination station.
        distance: physical distance in meters (also used as the edge weight).
        line: name of the subway line operating this connection.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if distance < 0:
            raise ValueError("Edge distance must not be negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (equal to the distance in meters)."""
        return self.distance

    def __repr__(self):
        return (f"Edge({self.source!r} -> {self.dest!r}, "
                f"{self.distance} m, line={self.line!r})")


class Graph:
    """Weighted directed graph stored as adjacency lists.

    Vertices are station numbers (integers). The graph also keeps a mapping
    from station names to the lines serving them, which is needed for
    transfer detection.

    Attributes:
        station_lines: dict mapping station name -> list of line names.
    """

    def __init__(self):
        self._adjacency: Dict[int, List[Edge]] = {}
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}

    # ------------------------------------------------------------------
    # Vertex management
    # ------------------------------------------------------------------
    def add_vertex(self, vertex):
        """Add a vertex (station number) if it does not exist yet."""
        self._adjacency.setdefault(vertex, [])

    def has_vertex(self, vertex):
        """Return True if the vertex exists in the graph."""
        return vertex in self._adjacency

    def vertices(self):
        """Return the list of all vertices."""
        return list(self._adjacency.keys())

    @property
    def vertex_count(self):
        """Number of vertices in the graph."""
        return len(self._adjacency)

    def set_station_lines(self, station_name, lines):
        """Record the lines serving a station, keeping the given order and removing duplicates."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def get_station_lines(self, station_name):
        """Return the list of lines serving a station (empty list if unknown)."""
        return list(self.station_lines.get(station_name, []))

    # ------------------------------------------------------------------
    # Edge management
    # ------------------------------------------------------------------
    def add_edge(self, edge):
        """Add a directed edge, creating its endpoint vertices when necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adjacency[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, vertex):
        """Return the outgoing edges of a vertex (empty list if none or unknown)."""
        return self._adjacency.get(vertex, [])

    def edges(self) -> Iterator[Edge]:
        """Iterate over all edges in the graph."""
        for edge_list in self._adjacency.values():
            for edge in edge_list:
                yield edge

    @property
    def edge_count(self):
        """Number of directed edges in the graph."""
        return self._edge_count

    def update_distance(self, source, dest, distance):
        """Update the distance of every edge going from source to dest.

        Returns:
            int: number of edges that were updated.
        """
        if distance < 0:
            raise ValueError("Distance must not be negative")
        updated = 0
        for edge in self._adjacency.get(source, []):
            if edge.dest == dest:
                edge.distance = distance
                updated += 1
        return updated
