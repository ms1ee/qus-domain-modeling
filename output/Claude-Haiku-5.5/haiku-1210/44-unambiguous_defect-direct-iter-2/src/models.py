"""Graph data structures for the Beijing Subway network.

The subway network is modelled as a weighted undirected graph. Stations are
vertices identified by integer station numbers (assigned by the caller, see
``network.py``). Each physical connection between two adjacent stations is an
``Edge`` whose weight is the distance in meters.

This module also contains helpers that normalize station and line names so
that user input and dataset names can be compared reliably.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

# Canonical main line names and the aliases that may appear in the dataset.
LINE_ALIASES: Dict[str, Tuple[str, ...]] = {
    "Line 1": ("1号线",),
    "Line 2": ("2号线",),
    "Line 4": ("4号线",),
    "Line 5": ("5号线",),
    "Line 6": ("6号线",),
    "Line 7": ("7号线",),
    "Line 8": ("8号线",),
    "Line 9": ("9号线",),
    "Line 10": ("10号线",),
    "Line 13": ("13号线",),
    "Line 14": ("14号线",),
    "Line 15": ("15号线",),
    "Line 16": ("16号线",),
    "Line 17": ("17号线",),
    "Changping Line": ("昌平线",),
    "Yizhuang Line": ("亦庄线",),
    "Fangshan Line": ("房山线",),
    "Airport Line": ("机场线",),
    "Batong Line": ("八通线",),
    "Daxing Line": ("大兴线",),
}

_LINE_LOOKUP: Dict[str, str] = {}
_STATION_SUFFIX = "站"


def _compact(text: object) -> str:
    """Remove all whitespace and lower-case the text."""
    return re.sub(r"\s+", "", str(text)).lower()


for _canonical, _aliases in LINE_ALIASES.items():
    _LINE_LOOKUP[_compact(_canonical)] = _canonical
    for _alias in _aliases:
        _LINE_LOOKUP[_compact(_alias)] = _canonical


def normalize_station_name(name: object) -> str:
    """Return the lookup key for a station name.

    The key ignores case, whitespace and a trailing station suffix ("站"), so
    that "西直门站", "西直门" and " 西直门 " map to the same key.
    """
    key = _compact(name)
    if len(key) > 1 and key.endswith(_STATION_SUFFIX):
        key = key[: -len(_STATION_SUFFIX)]
    return key


@lru_cache(maxsize=None)
def line_key(line_name: object) -> str:
    """Return a canonical comparison key for a line name.

    Known main lines map to their canonical name (for example "1号线" and
    "line 1" both map to "Line 1"). Unknown lines map to their compacted,
    lower-cased name.
    """
    key = _compact(line_name)
    return _LINE_LOOKUP.get(key, key)


def canonical_line_name(line_name: object) -> str:
    """Return a display name for a line, using the canonical name when known."""
    text = " ".join(str(line_name).split())
    return _LINE_LOOKUP.get(_compact(text), text)


class Edge:
    """A weighted, undirected connection between two stations.

    Attributes:
        source: Station number of one endpoint.
        dest: Station number of the other endpoint.
        distance: Physical distance in meters.
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: int, line: str) -> None:
        if distance < 0:
            raise ValueError("edge distance must be non-negative")
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self) -> int:
        """The edge weight used by shortest path algorithms (meters)."""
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
        raise ValueError("vertex %s is not an endpoint of this edge" % vertex)

    def __repr__(self) -> str:
        return "Edge(%r, %r, %r, %r)" % (self.source, self.dest, self.distance, self.line)


class Graph:
    """Weighted undirected graph stored as adjacency lists.

    Station numbers are vertices. Each edge object is stored in the adjacency
    list of both of its endpoints. ``station_lines`` maps station names to the
    lines serving them; it is kept here so that transfer stations can be
    identified from the graph alone.
    """

    def __init__(self) -> None:
        self._adj: Dict[int, List[Edge]] = {}
        self._edge_count = 0
        self.station_lines: Dict[str, List[str]] = {}

    def add_vertex(self, vertex: int) -> None:
        """Add a vertex if it does not exist yet."""
        self._adj.setdefault(vertex, [])

    def has_vertex(self, vertex: int) -> bool:
        """Return True if the vertex exists in the graph."""
        return vertex in self._adj

    def vertices(self) -> List[int]:
        """Return all vertex (station number) identifiers."""
        return list(self._adj.keys())

    def adj(self, vertex: int) -> List[Edge]:
        """Return the list of edges incident to ``vertex``.

        Raises:
            KeyError: If the vertex does not exist.
        """
        if vertex not in self._adj:
            raise KeyError("unknown vertex: %s" % vertex)
        return self._adj[vertex]

    def add_edge(self, edge: Edge) -> None:
        """Insert an undirected edge, creating missing endpoint vertices."""
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self._adj[edge.source].append(edge)
        if edge.dest != edge.source:
            self._adj[edge.dest].append(edge)
        self._edge_count += 1

    def edges(self) -> List[Edge]:
        """Return every edge exactly once."""
        result: List[Edge] = []
        for vertex, incident in self._adj.items():
            for edge in incident:
                if edge.source == vertex:
                    result.append(edge)
        return result

    def remove_edges_between(self, u: int, v: int) -> int:
        """Remove every edge joining ``u`` and ``v``.

        Returns:
            The number of removed edges.
        """
        targets = {u, v}
        removed = [e for e in self.edges() if {e.source, e.dest} == targets]
        removed_ids = {id(e) for e in removed}
        for vertex in targets:
            if vertex in self._adj:
                self._adj[vertex] = [e for e in self._adj[vertex] if id(e) not in removed_ids]
        self._edge_count -= len(removed)
        return len(removed)

    def set_station_lines(self, station_name: str, lines: List[str]) -> None:
        """Set the list of lines serving a station."""
        self.station_lines[station_name] = list(lines)

    def get_station_lines(self, station_name: str) -> List[str]:
        """Return a copy of the lines serving a station (empty if unknown)."""
        return list(self.station_lines.get(station_name, []))

    def vertex_count(self) -> int:
        """Return the number of vertices."""
        return len(self._adj)

    def edge_count(self) -> int:
        """Return the number of edges."""
        return self._edge_count
