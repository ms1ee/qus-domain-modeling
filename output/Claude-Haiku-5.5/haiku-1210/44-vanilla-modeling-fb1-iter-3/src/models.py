"""Core domain models: edges, the weighted undirected graph, queries and routes."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


class Edge:
    """A weighted, line-labelled connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Distance between the stations in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> float:
        """Edge weight used by path algorithms (equal to the distance)."""
        return self.distance

    def other(self, vertex: int) -> int:
        """Return the endpoint opposite to ``vertex``.

        Raises:
            ValueError: If ``vertex`` is not an endpoint of this edge.
        """
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"Vertex {vertex} is not an endpoint of edge {self!r}")

    def __repr__(self) -> str:
        return (
            f"Edge({self.source}, {self.dest}, {self.distance}, {self.line!r})"
        )


class Graph:
    """Weighted undirected graph with adjacency lists.

    Station numbers are assigned by the caller. The graph also keeps a
    mapping from station names to the lines serving them.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    # ----- node management -------------------------------------------------
    def add_node(self, vertex: int) -> None:
        """Add a station number as a node if it is not already present."""
        self._adj.setdefault(vertex, [])

    def has_node(self, vertex: int) -> bool:
        """Return True if ``vertex`` is a node of the graph."""
        return vertex in self._adj

    def nodes(self) -> List[int]:
        """Return all station numbers in the graph."""
        return list(self._adj.keys())

    @property
    def node_count(self) -> int:
        """Number of nodes (stations) in the graph."""
        return len(self._adj)

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge: Edge) -> None:
        """Insert an undirected edge into the graph.

        Raises:
            ValueError: If the edge is a self-loop or has a negative distance.
        """
        if edge.source == edge.dest:
            raise ValueError("Self-loop edges are not allowed")
        if edge.distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adj(self, vertex: int) -> List[Edge]:
        """Return the list of edges incident to ``vertex``."""
        return self._adj.get(vertex, [])

    def edges(self) -> List[Edge]:
        """Return a copy of the list of all edges (each stored once)."""
        return list(self._edges)

    @property
    def edge_count(self) -> int:
        """Number of undirected edges in the graph."""
        return len(self._edges)

    # ----- station line information ----------------------------------------
    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Record the lines serving a station (by station name)."""
        self.station_lines[station_name] = list(lines)


@dataclass
class Transfer:
    """A transfer event at a station between two lines."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Query:
    """A passenger query for a route between two stations."""

    start_station_name: str
    end_station_name: str
    mode: str
    timestamp: _dt.datetime


@dataclass
class Route:
    """The result of a path calculation together with its fare and time.

    Attributes:
        stations: Station names in travel order, from start to end.
        edges: Edges traversed, in order (``len(edges) == len(stations) - 1``).
        total_distance_meters: Sum of the traversed distances in meters.
        transfer_count: Number of line changes along the route.
        estimated_time_minutes: Estimated travel time in minutes.
        fare_yuan: Fare in yuan.
        lines: Distinct line names involved, in order of first use.
        transfers: Transfer events along the route.
    """

    stations: List[str]
    edges: List[Edge]
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    fare_yuan: int
    lines: List[str]
    transfers: List[Transfer]
