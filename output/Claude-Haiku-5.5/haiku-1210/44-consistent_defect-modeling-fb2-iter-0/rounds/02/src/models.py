"""Graph and subway network data models.

``Graph`` is a generic weighted directed graph whose vertices are integer
station numbers. Station numbers are assigned by the caller (here,
``SubwayNetwork``), never by ``Graph`` itself.
"""
from __future__ import annotations

import difflib
from datetime import datetime


class StationNotFoundError(KeyError):
    """Raised when a station name cannot be resolved to any known station."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name

    def __str__(self):
        return f"Station not found: {self.name!r}"


class Edge:
    """A directed, weighted connection between two station numbers.

    Attributes:
        source: Station number of the origin.
        dest: Station number of the destination.
        distance: Physical distance in meters (also used as the edge weight).
        line: Name of the subway line the connection belongs to.
    """

    __slots__ = ("source", "dest", "distance", "line")

    def __init__(self, source, dest, distance, line):
        self.source = source
        self.dest = dest
        self.distance = distance
        self.line = line

    @property
    def weight(self):
        """Edge weight used by shortest-path algorithms (= distance in meters)."""
        return self.distance

    def __repr__(self):
        return f"Edge({self.source}->{self.dest}, {self.distance}m, {self.line!r})"


class Graph:
    """Weighted directed graph with adjacency lists.

    Attributes:
        adj: dict mapping station number -> list of outgoing ``Edge`` objects.
        station_lines: dict mapping station name -> list of line names serving it.
    """

    def __init__(self):
        self.adj = {}
        self.station_lines = {}

    def add_vertex(self, vertex):
        """Ensure a vertex (station number) exists in the graph."""
        self.adj.setdefault(vertex, [])

    def set_station_lines(self, station_name, lines):
        """Set the (de-duplicated, order-preserving) lines serving a station."""
        unique = []
        for line in lines:
            if line not in unique:
                unique.append(line)
        self.station_lines[station_name] = unique

    def add_edge(self, edge):
        """Add a directed edge. Usable only in its listed direction.

        Raises:
            ValueError: If the edge distance is negative.
        """
        if edge.distance < 0:
            raise ValueError("Edge distance must be non-negative")
        self.add_vertex(edge.source)
        self.add_vertex(edge.dest)
        self.adj[edge.source].append(edge)

    def adjacent(self, vertex):
        """Return the outgoing edges of a vertex (empty list if unknown)."""
        return self.adj.get(vertex, [])

    def vertices(self):
        """Return all vertex (station number) identifiers."""
        return list(self.adj.keys())

    def edges(self):
        """Return all edges in the graph."""
        return [edge for edges in self.adj.values() for edge in edges]

    def vertex_count(self):
        return len(self.adj)

    def edge_count(self):
        return sum(len(edges) for edges in self.adj.values())

    def update_edge_distance(self, source, dest, distance):
        """Update the distance of all edges source->dest.

        Returns:
            int: Number of edges updated.
        """
        count = 0
        for edge in self.adj.get(source, []):
            if edge.dest == dest:
                edge.distance = distance
                count += 1
        return count


class SubwayNetwork:
    """Subway network model: stations, lines and connections on top of a ``Graph``.

    Attributes:
        name: Human-readable network name.
        data_source: Where the data came from.
        last_updated: Timestamp of the last load/update.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        graph: The underlying ``Graph``.
        line_stations: dict line name -> ordered list of station names.
    """

    def __init__(self, name="Beijing Subway", data_source="", data=None):
        self.name = name
        self.data_source = data_source
        self.last_updated = datetime.now()
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.line_stations = {}
        self._normalized_index = {}
        if data is not None:
            self.load_data(data)

    # ------------------------------------------------------------------
    # Loading and construction
    # ------------------------------------------------------------------
    @staticmethod
    def normalize_name(name):
        """Normalize a station name for lookup (case- and whitespace-insensitive)."""
        return "".join(str(name).split()).lower()

    def load_data(self, data):
        """Populate the network from the parsed dataset dictionary."""
        for station in data.get("stations", []):
            self.add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
        self.last_updated = datetime.now()

    def add_station(self, name, lines=()):
        """Add a station (or extend an existing one's lines). Returns its number."""
        name = str(name).strip()
        if not name:
            raise ValueError("Station name must not be empty")
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self._normalized_index[self.normalize_name(name)] = name
            self.graph.set_station_lines(name, [])
        merged = list(self.graph.station_lines.get(name, []))
        for line in lines:
            if line not in merged:
                merged.append(line)
            stations = self.line_stations.setdefault(line, [])
            if name not in stations:
                stations.append(name)
        self.graph.set_station_lines(name, merged)
        return self.station_to_number[name]

    def _ensure_station(self, name, line):
        name = str(name).strip()
        if name in self.station_to_number:
            return self.station_to_number[name]
        return self.add_station(name, [line])

    def add_connection(self, source, dest, distance, line):
        """Add a directed connection source->dest on a line. Returns the Edge."""
        src = self._ensure_station(source, line)
        dst = self._ensure_station(dest, line)
        edge = Edge(src, dst, distance, line)
        self.graph.add_edge(edge)
        self.last_updated = datetime.now()
        return edge

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def has_station(self, name):
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number for an official station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """All official station names in numbering order."""
        return [self.number_to_station[i] for i in sorted(self.number_to_station)]

    def line_names(self):
        """Sorted names of all lines that serve at least one station."""
        return sorted(line for line, stations in self.line_stations.items() if stations)

    def stations_on_line(self, line):
        return list(self.line_stations.get(line, []))

    def lines_of(self, name):
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        return len(self.lines_of(name)) > 1

    def transfer_stations(self):
        return [name for name in self.station_names() if self.is_transfer_station(name)]

    def edge_count(self):
        return self.graph.edge_count()

    def resolve_station(self, user_input):
        """Resolve user input to an official station name.

        Returns:
            tuple[str, bool]: (official name, True if matched approximately to
            the nearest station rather than exactly).

        Raises:
            StationNotFoundError: If no station is close enough to the input.
        """
        key = self.normalize_name(user_input)
        if not key:
            raise StationNotFoundError(user_input)
        if key in self._normalized_index:
            return self._normalized_index[key], False
        matches = difflib.get_close_matches(key, list(self._normalized_index), n=1, cutoff=0.6)
        if matches:
            return self._normalized_index[matches[0]], True
        raise StationNotFoundError(user_input)

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------
    def rename_station(self, old, new):
        """Rename a station while keeping its number and connections."""
        if old not in self.station_to_number:
            raise StationNotFoundError(old)
        new = str(new).strip()
        if not new:
            raise ValueError("New station name must not be empty")
        if new == old:
            return
        if new in self.station_to_number:
            raise ValueError(f"Station {new!r} already exists")
        number = self.station_to_number.pop(old)
        self.station_to_number[new] = number
        self.number_to_station[number] = new
        old_key = self.normalize_name(old)
        if self._normalized_index.get(old_key) == old:
            del self._normalized_index[old_key]
        self._normalized_index[self.normalize_name(new)] = new
        self.graph.station_lines[new] = self.graph.station_lines.pop(old, [])
        for stations in self.line_stations.values():
            for i, station in enumerate(stations):
                if station == old:
                    stations[i] = new
        self.last_updated = datetime.now()

    def set_station_lines(self, name, lines):
        """Replace the set of lines serving a station, keeping line indexes consistent."""
        if name not in self.station_to_number:
            raise StationNotFoundError(name)
        new_lines = list(dict.fromkeys(lines))
        old_lines = self.graph.station_lines.get(name, [])
        for line in old_lines:
            if line not in new_lines:
                stations = self.line_stations.get(line, [])
                if name in stations:
                    stations.remove(name)
        for line in new_lines:
            stations = self.line_stations.setdefault(line, [])
            if name not in stations:
                stations.append(name)
        self.graph.set_station_lines(name, new_lines)
        self.last_updated = datetime.now()

    def update_distance(self, source, dest, distance):
        """Update distance between two adjacent stations in both directions.

        Returns:
            int: Number of edges updated (0 if the stations are not connected).
        """
        if distance <= 0:
            raise ValueError("Distance must be positive")
        src = self.number_of(source)
        dst = self.number_of(dest)
        count = self.graph.update_edge_distance(src, dst, distance)
        count += self.graph.update_edge_distance(dst, src, distance)
        self.last_updated = datetime.now()
        return count
