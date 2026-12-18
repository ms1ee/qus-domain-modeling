"""Subway network model: station mapping, graph construction and data updates."""

from __future__ import annotations

import re
from collections import defaultdict, deque

from models import Edge, Graph


class StationNotFoundError(ValueError):
    """Raised when a station name is not part of the network."""


def _natural_key(text):
    """Sort key that orders embedded numbers numerically (Line 2 < Line 10)."""
    parts = re.split(r"(\d+)", text)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


class SubwayNetwork:
    """Holds the weighted undirected station graph plus name/number mappings.

    Attributes:
        graph: the ``Graph`` whose vertices are station numbers.
        station_to_number: dict mapping official station names to numbers.
        number_to_station: reverse mapping from numbers to names.
        line_edges: dict mapping line name to the edges that belong to it.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_edges = {}
        self._next_number = 1

    # ----- construction ---------------------------------------------------
    @classmethod
    def from_data(cls, data):
        """Build a network from the dict produced by ``data_loader.load_subway_data``."""
        network = cls()
        for station in data.get("stations", []):
            network.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            network.add_connection(
                conn["source"], conn["dest"], int(conn["distance"]), conn["line"]
            )
        return network

    def add_station(self, name, lines=()):
        """Add a station (or merge new lines into an existing one). Returns its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("Station name cannot be empty")
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        merged = list(self.graph.station_lines[name])
        for line in lines:
            if line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def add_connection(self, source, dest, distance, line):
        """Add a direct connection between two stations on ``line``.

        Connections are undirected; a duplicate connection between the same pair
        of stations is ignored and the existing edge is returned.
        """
        if source == dest:
            raise ValueError("A station cannot be connected to itself")
        if distance <= 0:
            raise ValueError(f"Distance between {source} and {dest} must be positive")
        a = self.add_station(source, [line])
        b = self.add_station(dest, [line])
        existing = self.graph.find_edge(a, b)
        if existing is not None:
            return existing
        edge = Edge(a, b, distance, line)
        self.graph.add_edge(edge)
        self.line_edges.setdefault(line, []).append(edge)
        return edge

    # ----- queries --------------------------------------------------------
    def has_station(self, name):
        return name in self.station_to_number

    def number_of(self, name):
        """Return the number of a station name, raising StationNotFoundError if unknown."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def name_of(self, number):
        return self.number_to_station[number]

    def station_names(self):
        return sorted(self.station_to_number, key=_natural_key)

    def lines_of(self, name):
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self):
        lines = set(self.line_edges)
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines, key=_natural_key)

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [n for n in self.station_names() if len(self.lines_of(n)) > 1]

    def line_stations(self, line):
        """Return the station names of ``line`` in physical order (best effort)."""
        edges = self.line_edges.get(line, [])
        if not edges:
            return []
        adj = defaultdict(list)
        for edge in edges:
            adj[edge.source].append(edge.dest)
            adj[edge.dest].append(edge.source)
        ends = [v for v in adj if len(adj[v]) == 1]
        start = ends[0] if ends else next(iter(adj))
        order, seen = [], set()
        current = start
        while current is not None and current not in seen:
            seen.add(current)
            order.append(current)
            nxt = [w for w in adj[current] if w not in seen]
            current = nxt[0] if nxt else None
        for v in adj:
            if v not in seen:
                order.append(v)
        return [self.number_to_station[v] for v in order]

    # ----- updates --------------------------------------------------------
    def add_line(self, line, stations, distances):
        """Add a new line from an ordered station list and consecutive distances."""
        if line in self.line_edges:
            raise ValueError(f"Line '{line}' already exists")
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for i, distance in enumerate(distances):
            self.add_connection(stations[i], stations[i + 1], int(distance), line)

    def set_station_lines(self, name, lines):
        """Replace the line list of an existing station."""
        self.number_of(name)
        self.graph.set_station_lines(name, list(dict.fromkeys(lines)))

    def rename_station(self, old_name, new_name):
        """Rename a station while keeping its number and connections."""
        new_name = new_name.strip()
        if not new_name:
            raise ValueError("New station name cannot be empty")
        if new_name in self.station_to_number:
            raise ValueError(f"Station '{new_name}' already exists")
        number = self.number_of(old_name)
        del self.station_to_number[old_name]
        self.station_to_number[new_name] = number
        self.number_to_station[number] = new_name
        self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name)

    def update_distance(self, a, b, distance):
        """Update the distance of the direct connection between two stations."""
        if distance <= 0:
            raise ValueError("Distance must be positive")
        edge = self.graph.find_edge(self.number_of(a), self.number_of(b))
        if edge is None:
            raise ValueError(f"No direct connection between '{a}' and '{b}'")
        edge.distance = int(distance)

    # ----- export ---------------------------------------------------------
    def to_dict(self):
        """Serialize the network back to the ``subway_data.json`` structure."""
        stations = [{"name": n, "lines": self.lines_of(n)} for n in self.station_names()]
        connections = [
            {
                "source": self.name_of(e.source),
                "dest": self.name_of(e.dest),
                "distance": e.distance,
                "line": e.line,
            }
            for e in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    def is_connected(self):
        """Return True if every station is reachable from every other station."""
        vertices = self.graph.vertices()
        if not vertices:
            return True
        seen = {vertices[0]}
        queue = deque([vertices[0]])
        while queue:
            v = queue.popleft()
            for edge in self.graph.adj(v):
                w = edge.other(v)
                if w not in seen:
                    seen.add(w)
                    queue.append(w)
        return len(seen) == len(vertices)
