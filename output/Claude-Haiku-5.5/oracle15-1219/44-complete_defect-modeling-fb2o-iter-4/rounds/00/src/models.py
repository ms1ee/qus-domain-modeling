"""Core domain models for the Beijing Subway fare calculation system.

This module contains:
  * helper functions for normalising station and line names,
  * the ``Edge`` class (a weighted connection between two stations),
  * the ``Graph`` class (a weighted undirected graph with adjacency lists),
  * the ``Query`` class (a validated user request),
  * the ``Route`` class (the result of a path calculation).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Set


def clean_name(value) -> str:
    """Return ``value`` as a string with internal whitespace collapsed and ends stripped.

    ``None`` is converted to an empty string.
    """
    if value is None:
        return ""
    return " ".join(str(value).split())


def normalize_line(name) -> str:
    """Return a case-insensitive, whitespace-normalised key for a line name."""
    return clean_name(name).lower()


class Edge:
    """A weighted connection between two stations.

    ``source`` and ``dest`` are station numbers assigned by the caller.
    ``distance`` is the physical distance in meters and ``weight`` equals it.
    ``line`` is the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source: int, dest: int, distance: float, line: str) -> None:
        self.source = source
        self.dest = dest
        self.distance = float(distance)
        self.line = clean_name(line)

    @property
    def weight(self) -> float:
        """Edge weight used by the shortest-path algorithm (the distance in meters)."""
        return self.distance

    def __repr__(self) -> str:
        return (
            f"Edge(source={self.source}, dest={self.dest}, "
            f"distance={self.distance}, line={self.line!r})"
        )


class Graph:
    """Weighted undirected graph of subway stations.

    Station numbers are assigned by the caller through ``register_station``.
    Every undirected connection is stored twice in ``adjacency_list``: once
    for each endpoint.
    """

    def __init__(self) -> None:
        # Station name -> station number.
        self.station_to_number: Dict[str, int] = {}
        # Station number -> station name.
        self.number_to_station: Dict[int, str] = {}
        # Station number -> outgoing edges.
        self.adjacency_list: Dict[int, List[Edge]] = {}
        # Station name -> lines serving the station.
        self.station_lines: Dict[str, List[str]] = {}

    # ------------------------------------------------------------------ #
    # Station management
    # ------------------------------------------------------------------ #
    def register_station(self, name: str, number: int) -> None:
        """Register a station with a caller-assigned number."""
        name = clean_name(name)
        if not name:
            raise ValueError("station name must not be empty")
        if name in self.station_to_number and self.station_to_number[name] != number:
            raise ValueError(f"station '{name}' is already registered with another number")
        if number in self.number_to_station and self.number_to_station[number] != name:
            raise ValueError(
                f"number {number} is already used by '{self.number_to_station[number]}'"
            )
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.adjacency_list.setdefault(number, [])
        self.station_lines.setdefault(name, [])

    def set_station_lines(self, station_name: str, lines) -> None:
        """Replace the list of lines serving a station (duplicates are removed)."""
        name = clean_name(station_name)
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")
        unique: List[str] = []
        for line in lines:
            cleaned = clean_name(line)
            if cleaned and cleaned not in unique:
                unique.append(cleaned)
        self.station_lines[name] = unique

    def has_station(self, name: str) -> bool:
        """Return True if a station with this exact name is registered."""
        return clean_name(name) in self.station_to_number

    def get_number(self, name: str) -> int:
        """Return the number of a station by name."""
        return self.station_to_number[clean_name(name)]

    def get_name(self, number: int) -> str:
        """Return the name of a station by number."""
        return self.number_to_station[number]

    # ------------------------------------------------------------------ #
    # Edge management
    # ------------------------------------------------------------------ #
    def add_edge(self, edge: Edge) -> None:
        """Add an undirected connection between two registered stations."""
        for number in (edge.source, edge.dest):
            if number not in self.number_to_station:
                raise KeyError(f"unknown station number {number}")
        self.adjacency_list[edge.source].append(edge)
        self.adjacency_list[edge.dest].append(
            Edge(edge.dest, edge.source, edge.distance, edge.line)
        )

    def neighbors(self, number: int) -> List[Edge]:
        """Return the outgoing edges of a station number."""
        return self.adjacency_list.get(number, [])

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    @property
    def station_count(self) -> int:
        return len(self.number_to_station)

    @property
    def edge_count(self) -> int:
        """Number of undirected connections."""
        return sum(len(edges) for edges in self.adjacency_list.values()) // 2

    def line_names(self) -> List[str]:
        """Return the sorted list of all line names known to the graph."""
        names: Set[str] = set()
        for lines in self.station_lines.values():
            names.update(lines)
        for edges in self.adjacency_list.values():
            for edge in edges:
                if edge.line:
                    names.add(edge.line)
        return sorted(names)

    @property
    def memory_usage_mb(self) -> float:
        """Approximate memory footprint of the graph structures in megabytes."""
        total = (
            sys.getsizeof(self.station_to_number)
            + sys.getsizeof(self.number_to_station)
            + sys.getsizeof(self.adjacency_list)
            + sys.getsizeof(self.station_lines)
        )
        for edges in self.adjacency_list.values():
            total += sys.getsizeof(edges)
            for edge in edges:
                total += sys.getsizeof(edge)
        for lines in self.station_lines.values():
            total += sys.getsizeof(lines)
        return total / (1024.0 * 1024.0)


@dataclass
class Query:
    """A validated passenger query."""

    start_station: str
    end_station: str
    mode: str = "shortest_distance"
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class Route:
    """The result of a path calculation.

    ``station_names`` is the ordered list of stations from start to end.
    ``edges`` has one element fewer than ``station_names``; ``edges[i]``
    connects ``station_names[i]`` with ``station_names[i + 1]``.
    ``total_distance`` is in meters, ``estimated_time`` in minutes and
    ``fare`` in yuan.
    """

    station_names: List[str]
    edges: List[Edge]
    total_distance: float
    transfer_count: int
    estimated_time: float
    fare: int

    @property
    def lines_involved(self) -> List[str]:
        """Ordered list of unique line names used along the route."""
        result: List[str] = []
        for edge in self.edges:
            if edge.line not in result:
                result.append(edge.line)
        return result

    def segments(self) -> List[dict]:
        """Group consecutive edges on the same line into line segments."""
        result: List[dict] = []
        names = self.station_names
        for i, edge in enumerate(self.edges):
            if i == 0 or edge.line != self.edges[i - 1].line:
                result.append(
                    {
                        "line": edge.line,
                        "start": names[i],
                        "end": names[i + 1],
                        "stops": 1,
                    }
                )
            else:
                result[-1]["end"] = names[i + 1]
                result[-1]["stops"] += 1
        return result

    def transfers(self) -> List[dict]:
        """Return the transfer stations with the line changed from and to."""
        result: List[dict] = []
        for i in range(1, len(self.edges)):
            previous = self.edges[i - 1]
            current = self.edges[i]
            if previous.line != current.line:
                result.append(
                    {
                        "station": self.station_names[i],
                        "from_line": previous.line,
                        "to_line": current.line,
                    }
                )
        return result
