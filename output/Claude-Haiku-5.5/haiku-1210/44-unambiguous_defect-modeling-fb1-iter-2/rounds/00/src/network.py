"""Subway network model: station registry, line membership and graph management."""

import re

from .data_loader import DataLoadError
from .models import Edge, Graph


class UnknownStationError(KeyError):
    """Raised when a station name cannot be resolved to a station number."""

    def __str__(self):
        return str(self.args[0]) if self.args else "unknown station"


def normalize_name(text):
    """Normalize a station or line name for loose comparison.

    Removes whitespace, hyphens, underscores and apostrophes, lowercases the
    text and drops a trailing Chinese "站" (station) suffix.
    """
    value = re.sub(r"[\s\-_'\u2019\u00b7]", "", str(text)).lower()
    if value.endswith("站"):
        value = value[:-1]
    return value


class SubwayNetwork:
    """The Beijing Subway network: stations, lines, connections and the graph.

    Station numbers (vertices of the graph) are assigned here, starting at 1,
    and are kept in `station_to_number`.
    """

    def __init__(self, name="Beijing Subway", data_source="subway_data.json", version="1.0"):
        self.name = name
        self.data_source = data_source
        self.version = version
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._line_stations = {}  # line name -> set of station numbers
        self._next_number = 1

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    @classmethod
    def from_data(cls, data):
        """Build a network from the dict returned by data_loader.load_subway_data."""
        network = cls()
        try:
            for station in data.get("stations", []):
                network.add_station(station["name"], station.get("lines", []))
            for conn in data.get("connections", []):
                network.add_connection(conn["source"], conn["dest"],
                                       conn["distance"], conn["line"])
        except (KeyError, TypeError, ValueError) as exc:
            raise DataLoadError(f"malformed subway data: {exc}") from exc
        return network

    def add_station(self, name, lines=()):
        """Add a station (or extend an existing one with more lines).

        Returns:
            int: the station number.
        """
        clean = str(name).strip()
        if not clean:
            raise ValueError("station name must not be empty")
        if clean in self.station_to_number:
            number = self.station_to_number[clean]
        else:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[clean] = number
            self.number_to_station[number] = clean
            self.graph.add_vertex(number)

        merged = list(self.graph.station_lines.get(clean, []))
        for line in lines:
            text = str(line).strip()
            if text and text not in merged:
                merged.append(text)
        self.graph.set_station_lines(clean, merged)
        for line in merged:
            self._line_stations.setdefault(line, set()).add(number)
        return number

    def add_connection(self, source, dest, distance, line):
        """Add a direct connection between two stations on a line.

        Missing stations are created automatically.

        Returns:
            bool: True if a new connection was added, False if it already existed.
        """
        src_name = str(source).strip()
        dst_name = str(dest).strip()
        line_name = str(line).strip()
        if src_name == dst_name:
            raise ValueError("a connection must join two different stations")
        if not line_name:
            raise ValueError("connection line must not be empty")
        dist = float(distance)
        if dist != dist or dist < 0:
            raise ValueError(f"connection distance must be non-negative, got {distance!r}")
        src_number = self.add_station(src_name, [line_name])
        dst_number = self.add_station(dst_name, [line_name])
        return self.graph.add_edge(Edge(src_number, dst_number, dist, line_name))

    def add_line(self, line_name, station_names, distances):
        """Add a new line from an ordered station list.

        Args:
            line_name: name of the new line; must not already exist.
            station_names: ordered list of station names (at least two).
            distances: distances in meters between consecutive stations
                (length must be len(station_names) - 1).
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name must not be empty")
        if self._line_stations.get(line):
            raise ValueError(f"line '{line}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        for index, dist in enumerate(distances):
            self.add_connection(names[index], names[index + 1], dist, line)

    # ------------------------------------------------------------------ #
    # Updates
    # ------------------------------------------------------------------ #
    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its line membership.

        Note: removing a line from a station does not delete existing
        connections of that line; use update_distance for distance edits.

        Returns:
            str: the (possibly new) station name.
        """
        number = self.number_of(old_name)
        current = self.number_to_station[number]
        if new_name is not None and str(new_name).strip():
            new = str(new_name).strip()
            if new != current:
                if new in self.station_to_number:
                    raise ValueError(f"station '{new}' already exists")
                del self.station_to_number[current]
                self.station_to_number[new] = number
                self.number_to_station[number] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(current, [])
                current = new

        lines = list(self.graph.station_lines.get(current, []))
        for line in add_lines:
            text = str(line).strip()
            if text and text not in lines:
                lines.append(text)
            if text:
                self._line_stations.setdefault(text, set()).add(number)
        for line in remove_lines:
            text = str(line).strip()
            if text in lines:
                lines.remove(text)
            members = self._line_stations.get(text)
            if members is not None:
                members.discard(number)
        self.graph.station_lines[current] = lines
        return current

    def update_distance(self, a, b, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Returns:
            int: number of connections updated (0 if none matched).
        """
        na = self.number_of(a)
        nb = self.number_of(b)
        dist = float(distance)
        if dist != dist or dist <= 0:
            raise ValueError("distance must be a positive number of meters")
        count = 0
        for edge in self.graph.find_edges(na, nb):
            if line is None or edge.line == line:
                edge.distance = dist
                count += 1
        return count

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    @property
    def station_count(self):
        return len(self.station_to_number)

    def number_of(self, name):
        """Return the station number for an exact station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise UnknownStationError(f"unknown station '{name}'") from exc

    def name_of(self, number):
        """Return the station name for a station number."""
        try:
            return self.number_to_station[number]
        except KeyError as exc:
            raise UnknownStationError(f"unknown station number {number}") from exc

    def has_station(self, name):
        return name in self.station_to_number

    def find_station(self, text):
        """Resolve user input to a canonical station name, or None if unknown."""
        if text in self.station_to_number:
            return text
        target = normalize_name(text)
        if not target:
            return None
        for name in self.station_to_number:
            if normalize_name(name) == target:
                return name
        return None

    def station_names(self):
        return sorted(self.station_to_number.keys())

    def lines_of(self, name):
        """Return the list of line names serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def line_names(self):
        """Return the sorted list of line names that have at least one station."""
        return sorted(line for line, members in self._line_stations.items() if members)

    def find_line(self, text):
        """Resolve user input to a canonical line name, or None if unknown.

        Accepts exact names, normalized names, and bare numbers such as "1"
        (interpreted as "Line 1").
        """
        names = self.line_names()
        if text in names:
            return text
        candidates = {normalize_name(text), normalize_name("Line " + str(text))}
        for name in names:
            if normalize_name(name) in candidates:
                return name
        return None

    def stations_on_line(self, line):
        """Return the sorted station names served by a line."""
        return sorted(self.name_of(n) for n in self._line_stations.get(line, ()))

    def transfer_stations(self):
        """Return sorted names of stations served by more than one line."""
        return sorted(name for name, lines in self.graph.station_lines.items() if len(lines) > 1)
