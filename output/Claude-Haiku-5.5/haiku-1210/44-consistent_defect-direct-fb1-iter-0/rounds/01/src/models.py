"""Graph data structures for the Beijing Subway network.

Station numbers are assigned by the caller (see ``network.SubwayNetwork``).
The ``Graph`` only treats them as opaque integer vertices. Edges are stored
in a directed adjacency list: each connection is usable only in the
direction in which it was added.
"""

from typing import Dict, Iterator, List, Optional, Sequence


class Edge:
    """A directed, weighted connection between two stations.

    Attributes:
        source: Station number of the origin station.
        dest: Station number of the destination station.
        weight: Actual inter-station distance in meters (used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if distance < 0:
            raise ValueError(f"edge distance must be non-negative, got {distance}")
        self.source = source
        self.dest = dest
        self.weight = distance
        self.line = line

    @property
    def distance(self) -> int:
        """Alias of ``weight`` expressed as the physical distance in meters."""
        return self.weight

    def __repr__(self) -> str:
        return f"Edge({self.source}->{self.dest}, {self.weight}m, line={self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        station_lines: Mapping from station name to the list of line names
            that serve the station.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self.station_lines: Dict[str, List[str]] = {}
        self._edge_count = 0

    # ----- vertex management -------------------------------------------------
    def add_vertex(self, v: int) -> None:
        """Ensure vertex ``v`` exists in the graph."""
        self._adj.setdefault(v, [])

    def has_vertex(self, v: int) -> bool:
        """Return True if vertex ``v`` exists."""
        return v in self._adj

    def vertices(self) -> List[int]:
        """Return all vertex (station number) identifiers."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name: str, lines: Sequence[str]) -> None:
        """Set the line membership of a station, removing duplicates while keeping order."""
        unique: List[str] = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    # ----- edge management ---------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Add a directed edge, creating its endpoints if necessary."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        self._edge_count += 1

    def adjacent(self, v: int) -> List[Edge]:
        """Return the outgoing edges of vertex ``v``."""
        return self._adj.get(v, [])

    def find_edges(self, source: int, dest: int, line: Optional[str] = None) -> List[Edge]:
        """Return edges from ``source`` to ``dest`` (optionally restricted to ``line``)."""
        return [
            e for e in self._adj.get(source, [])
            if e.dest == dest and (line is None or e.line == line)
        ]

    def edges(self) -> Iterator[Edge]:
        """Iterate over all edges in the graph."""
        for edge_list in self._adj.values():
            yield from edge_list

    @property
    def num_vertices(self) -> int:
        """Number of vertices."""
        return len(self._adj)

    @property
    def num_edges(self) -> int:
        """Number of directed edges."""
        return self._edge_count
