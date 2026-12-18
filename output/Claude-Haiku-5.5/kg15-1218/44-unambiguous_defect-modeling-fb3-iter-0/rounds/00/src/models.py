"""
Core graph and domain models for the subway network.

Station numbers (integers) are the node identifiers used by the graph.
Station names are mapped to numbers by the network layer (see network.py).
"""

import math
from dataclasses import dataclass, field
from typing import Dict, Iterator, List


class SubwayDataError(Exception):
    """Raised when subway data or an update to the network is invalid."""


class StationNotFoundError(SubwayDataError):
    """Raised when a referenced station does not exist in the network."""


class Edge:
    """
    A weighted, undirected connection between two stations on one line.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line operating this connection.
    """

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("An edge cannot connect a station to itself")
        value = float(distance)
        if math.isnan(value) or math.isinf(value) or value < 0:
            raise ValueError(f"Invalid edge distance: {distance}")
        self.source = source
        self.dest = dest
        self.distance = value
        self.line = str(line)

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (distance in meters)."""
        return self.distance

    def other(self, node):
        """Return the endpoint opposite to ``node``."""
        if node == self.source:
            return self.dest
        if node == self.dest:
            return self.source
        raise ValueError(f"Node {node} is not an endpoint of this edge")

    def __repr__(self):
        return (f"Edge({self.source}, {self.dest}, distance={self.distance}, "
                f"line={self.line!r})")


@dataclass
class Station:
    """Station domain object."""
    station_id: int
    name: str
    is_transfer_station: bool = False


@dataclass
class Line:
    """Subway line domain object."""
    line_id: str
    name: str
    station_sequence: List[str] = field(default_factory=list)


class Graph:
    """
    Weighted undirected graph represented with adjacency lists.

    Nodes are station numbers assigned by the caller. Each edge object is
    stored in the adjacency lists of both of its endpoints.
    """

    def __init__(self):
        self.adjacency_list: Dict[int, List[Edge]] = {}
        # Station name -> list of line names serving that station.
        self.station_lines: Dict[str, List[str]] = {}
        self._edge_count = 0

    @property
    def node_count(self) -> int:
        """Number of nodes in the graph."""
        return len(self.adjacency_list)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges added to the graph."""
        return self._edge_count

    def has_node(self, node) -> bool:
        """Return True if ``node`` exists in the graph."""
        return node in self.adjacency_list

    def add_node(self, node):
        """Add an isolated node if it does not exist yet."""
        self.adjacency_list.setdefault(node, [])

    def add_edge(self, edge: Edge):
        """Add an undirected edge, creating its endpoints if needed."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(edge)
        self._edge_count += 1

    def neighbors(self, node) -> List[Edge]:
        """Return the edges incident to ``node`` (empty list if unknown)."""
        return self.adjacency_list.get(node, [])

    def edges(self) -> Iterator[Edge]:
        """Iterate over each undirected edge exactly once."""
        for node, incident in self.adjacency_list.items():
            for edge in incident:
                if edge.source == node:
                    yield edge

    def set_station_lines(self, station_name, lines):
        """Replace the list of lines serving a station (duplicates removed)."""
        self.station_lines[station_name] = list(dict.fromkeys(lines))

    def add_station_line(self, station_name, line):
        """Record that a station is served by ``line``."""
        lines = self.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    def __repr__(self):
        return f"Graph(nodes={self.node_count}, edges={self.edge_count})"
