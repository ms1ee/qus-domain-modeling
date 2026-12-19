"""Core domain models for the subway network and queries.

Contains the weighted undirected Graph, the Edge class, lightweight Station /
Line records, the Query record, and name normalisation helpers.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional


def normalize_station_name(text):
    """Return a canonical lookup key for a station name.

    Applies Unicode NFKC folding, lower-casing, removal of whitespace, hyphens
    and underscores, and strips a trailing Chinese '站' suffix.
    """
    key = unicodedata.normalize("NFKC", str(text)).strip().lower()
    key = re.sub(r"[\s_\-]+", "", key)
    if key.endswith("站") and len(key) > 1:
        key = key[:-1]
    return key


def normalize_line_name(text):
    """Return a canonical lookup key for a line name ('Line 1' == 'line1')."""
    key = unicodedata.normalize("NFKC", str(text)).strip().lower()
    return re.sub(r"\s+", "", key)


@dataclass(frozen=True)
class Station:
    """A subway station (domain model record)."""

    station_id: str
    name: str
    is_transfer_station: bool = False


@dataclass(frozen=True)
class Line:
    """A subway line (domain model record)."""

    line_id: str
    name: str


@dataclass
class Query:
    """A passenger query: start/end stations and search settings."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: str = ""


class Edge:
    """A weighted, undirected connection between two stations.

    ``source`` and ``dest`` are station numbers assigned by the caller.
    ``weight`` equals the physical distance in meters.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        if source == dest:
            raise ValueError("self-loop edges are not supported")
        distance = float(distance)
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by path algorithms (meters)."""
        return self.distance

    def other_end(self, vertex):
        """Return the endpoint of this edge opposite to ``vertex``."""
        if vertex == self.source:
            return self.dest
        if vertex == self.dest:
            return self.source
        raise ValueError(f"vertex {vertex!r} is not an endpoint of this edge")

    def __repr__(self):
        return f"Edge({self.source!r}, {self.dest!r}, {self.distance}, {self.line!r})"


class Graph:
    """Weighted undirected graph with adjacency lists.

    Nodes are station numbers (assigned by the caller). The graph also keeps
    ``station_lines`` mapping station names to the lines serving them.
    """

    def __init__(self):
        self._adj: Dict[object, List[Edge]] = {}
        self._edges: List[Edge] = []
        self.station_lines: Dict[str, List[str]] = {}

    # ----- node management -------------------------------------------------
    def add_node(self, vertex):
        """Ensure ``vertex`` exists in the graph."""
        self._adj.setdefault(vertex, [])

    def has_node(self, vertex):
        """Return True if ``vertex`` is a node of the graph."""
        return vertex in self._adj

    def nodes(self):
        """Return a list of all node identifiers."""
        return list(self._adj.keys())

    def set_station_lines(self, station_name, lines):
        """Record the lines that serve a station (by station name)."""
        self.station_lines[station_name] = list(lines)

    # ----- edge management -------------------------------------------------
    def add_edge(self, edge):
        """Add an undirected edge; both endpoints become nodes."""
        self.add_node(edge.source)
        self.add_node(edge.dest)
        self._adj[edge.source].append(edge)
        self._adj[edge.dest].append(edge)
        self._edges.append(edge)

    def adjacent(self, vertex):
        """Return a copy of the list of edges incident to ``vertex``."""
        return list(self._adj.get(vertex, ()))

    def edges(self):
        """Return all edges of the graph (each undirected edge once)."""
        return list(self._edges)

    @property
    def node_count(self):
        """Number of nodes (stations)."""
        return len(self._adj)

    @property
    def edge_count(self):
        """Number of undirected edges (connections)."""
        return len(self._edges)
