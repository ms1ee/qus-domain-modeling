"""Subway network model: station mapping, graph construction and data updates."""

import math
import re

from data_loader import load_subway_data
from models import Edge, Graph


class NetworkError(Exception):
    """Raised for invalid network queries or data update operations."""


def _natural_key(text):
    """Sort key so that 'Line 2' precedes 'Line 10'."""
    parts = re.split(r"(\d+)", text)
    return [int(part) if index % 2 == 1 else part.lower() for index, part in enumerate(parts)]


class SubwayNetwork:
    """Beijing Subway network built from the dataset.

    Station names are mapped to integer numbers (``station_to_number``) and the
    weighted undirected graph is stored in ``graph``. A station name appears once
    in the graph even if it serves several lines; a transfer happens when a path
    changes from one line to another at that station.

    Attributes:
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        graph: the ``Graph`` instance.
        build_issues: list of human-readable problems found while loading the data.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.build_issues = []
        self._next_number = 0
        self._build(data)

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _clean(text):
        """Normalize whitespace in a name; non-strings become ''."""
        if not isinstance(text, str):
            return ""
        return " ".join(text.split())

    @staticmethod
    def _line_key(text):
        """Comparison key for line names (ignores spaces and case)."""
        if not text:
            return ""
        return "".join(str(text).split()).casefold()

    @staticmethod
    def _is_valid_distance(value):
        """A distance must be a finite, positive number (not bool)."""
        return (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) and value > 0)

    def _clean_lines(self, values):
        """Clean a list of line names and remove duplicates."""
        result = []
        if not isinstance(values, list):
            return result
        for value in values:
            line = self._clean(value)
            if line and line not in result:
                result.append(line)
        return result

    def _register_station(self, name, lines):
        """Create a station (or merge lines into an existing one)."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, lines)
        else:
            merged = list(self.graph.station_lines.get(name, []))
            for line in lines:
                if line not in merged:
                    merged.append(line)
            self.graph.set_station_lines(name, merged)

    # ------------------------------------------------------------------- build
    def _build(self, data):
        """Populate stations and connections from the raw dataset."""
        for entry in data.get("stations", []) or []:
            if not isinstance(entry, dict):
                self.build_issues.append("Station entry is not an object")
                continue
            name = self._clean(entry.get("name"))
            if not name:
                self.build_issues.append("Station entry without a name")
                continue
            if name in self.station_to_number:
                self.build_issues.append(f"Duplicate station name in data: {name}")
            self._register_station(name, self._clean_lines(entry.get("lines")))

        for entry in data.get("connections", []) or []:
            if not isinstance(entry, dict):
                self.build_issues.append("Connection entry is not an object")
                continue
            src = self._clean(entry.get("source"))
            dst = self._clean(entry.get("dest"))
            line = self._clean(entry.get("line"))
            distance = entry.get("distance")
            if not src or not dst:
                self.build_issues.append(f"Connection without source/dest on line '{line}'")
                continue
            if src == dst:
                self.build_issues.append(f"Self-loop connection at station {src} ignored")
                continue
            if not self._is_valid_distance(distance):
                self.build_issues.append(
                    f"Invalid distance {distance!r} between {src} and {dst} ({line}); connection ignored")
                continue
            for name in (src, dst):
                if name not in self.station_to_number:
                    self.build_issues.append(
                        f"Connection {src} - {dst} ({line}) references unknown station '{name}'")
                    self._register_station(name, [line] if line else [])
            for name in (src, dst):
                if line and line not in self.graph.station_lines.get(name, []):
                    self.build_issues.append(f"Station '{name}' is not listed as serving line '{line}'")
            self.graph.add_edge(Edge(self.station_to_number[src], self.station_to_number[dst],
                                     int(round(distance)), line))

    # ------------------------------------------------------------------ queries
    @property
    def station_count(self):
        """Number of stations in the network."""
        return len(self.station_to_number)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def resolve_station_name(self, raw):
        """Standardize user input to an official station name.

        Matching is tolerant: surrounding/extra whitespace is ignored, an
        optional trailing '站' is accepted, and comparison is case-insensitive
        and ignores inner spaces.

        Returns:
            str or None: the official name, or None if no station matches.
        """
        if not isinstance(raw, str):
            return None
        text = self._clean(raw)
        if not text:
            return None
        candidates = [text]
        if text.endswith("站") and len(text) > 1:
            candidates.append(text[:-1].strip())
        for candidate in candidates:
            if candidate in self.station_to_number:
                return candidate
        wanted = {self._line_key(c) for c in candidates}
        for name in self.station_to_number:
            if self._line_key(name) in wanted:
                return name
        return None

    def resolve_line_name(self, raw):
        """Return the canonical line name matching ``raw`` or None."""
        key = self._line_key(raw)
        if not key:
            return None
        for name in self.line_names():
            if self._line_key(name) == key:
                return name
        return None

    def station_number(self, name):
        """Return the station number for an exact station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise NetworkError(f"Unknown station: {name}") from exc

    def station_name(self, number):
        """Return the station name for a station number."""
        try:
            return self.number_to_station[number]
        except KeyError as exc:
            raise NetworkError(f"Unknown station number: {number}") from exc

    def station_lines(self, name):
        """Return the list of lines serving the station."""
        if name not in self.station_to_number:
            raise NetworkError(f"Unknown station: {name}")
        return list(self.graph.station_lines.get(name, []))

    def stations(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names known to the network in natural order."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for edge in self.graph.edges():
            if edge.line:
                names.add(edge.line)
        return sorted(names, key=_natural_key)

    def line_stations(self, line):
        """Return the station names served by connections of ``line``."""
        numbers = set()
        for edge in self.graph.edges():
            if edge.line == line:
                numbers.add(edge.source)
                numbers.add(edge.dest)
        return [self.number_to_station[n] for n in sorted(numbers)]

    # -------------------------------------------------------------- updates
    def add_station(self, name, lines=()):
        """Add a new station. Returns its station number."""
        clean_name = self._clean(name)
        if not clean_name:
            raise NetworkError("Station name must not be empty")
        if clean_name in self.station_to_number:
            raise NetworkError(f"Station already exists: {clean_name}")
        self._register_station(clean_name, self._clean_lines(list(lines)))
        return self.station_to_number[clean_name]

    def add_connection(self, src_name, dst_name, distance, line):
        """Add a connection between two existing stations on ``line``.

        The line is added to the station line lists of both endpoints if needed.

        Returns:
            Edge: the newly created edge.
        """
        src = self._clean(src_name)
        dst = self._clean(dst_name)
        line = self._clean(line)
        if src not in self.station_to_number:
            raise NetworkError(f"Unknown station: {src}")
        if dst not in self.station_to_number:
            raise NetworkError(f"Unknown station: {dst}")
        if src == dst:
            raise NetworkError("A connection must join two different stations")
        if not line:
            raise NetworkError("Line name must not be empty")
        if not self._is_valid_distance(distance):
            raise NetworkError(f"Distance must be a positive number of meters, got {distance!r}")
        for name in (src, dst):
            lines = list(self.graph.station_lines.get(name, []))
            if line not in lines:
                lines.append(line)
                self.graph.set_station_lines(name, lines)
        edge = Edge(self.station_to_number[src], self.station_to_number[dst], int(round(distance)), line)
        self.graph.add_edge(edge)
        return edge

    def add_line(self, line, stations, distances):
        """Add a new line as an ordered station sequence.

        Args:
            line: new line name (must not already exist).
            stations: ordered list of station names; unknown names are created.
            distances: distances in meters between consecutive stations
                (``len(stations) - 1`` values).
        """
        line_name = self._clean(line)
        if not line_name:
            raise NetworkError("Line name must not be empty")
        if self.resolve_line_name(line_name) is not None:
            raise NetworkError(f"Line already exists: {line_name}")
        names = [self._clean(s) for s in stations]
        if len(names) < 2:
            raise NetworkError("A line needs at least two stations")
        if any(not n for n in names):
            raise NetworkError("Station names must not be empty")
        if len(set(names)) != len(names):
            raise NetworkError("A line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise NetworkError("Number of distances must equal number of stations minus one")
        for value in distances:
            if not self._is_valid_distance(value):
                raise NetworkError(f"Invalid distance: {value!r}")
        for name in names:
            if name not in self.station_to_number:
                self._register_station(name, [line_name])
        for index, distance in enumerate(distances):
            self.add_connection(names[index], names[index + 1], distance, line_name)

    def modify_station(self, name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change the lines serving it.

        Returns:
            str: the (possibly new) station name.
        """
        current = self._clean(name)
        if current not in self.station_to_number:
            raise NetworkError(f"Unknown station: {current}")
        target = current
        if new_name is not None:
            candidate = self._clean(new_name)
            if not candidate:
                raise NetworkError("New station name must not be empty")
            if candidate != current:
                if candidate in self.station_to_number:
                    raise NetworkError(f"Station already exists: {candidate}")
                number = self.station_to_number.pop(current)
                self.station_to_number[candidate] = number
                self.number_to_station[number] = candidate
                self.graph.rename_station(current, candidate)
                target = candidate
        lines = list(self.graph.station_lines.get(target, []))
        for line in self._clean_lines(list(add_lines)):
            if line not in lines:
                lines.append(line)
        for line in self._clean_lines(list(remove_lines)):
            if line in lines:
                lines.remove(line)
        self.graph.set_station_lines(target, lines)
        return target

    def update_distance(self, src_name, dst_name, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            src_name, dst_name: exact station names.
            distance: new distance in meters (positive number).
            line: restrict the update to this line (optional).

        Returns:
            int: number of edges updated.
        """
        if not self._is_valid_distance(distance):
            raise NetworkError(f"Distance must be a positive number of meters, got {distance!r}")
        u = self.station_number(self._clean(src_name))
        v = self.station_number(self._clean(dst_name))
        edges = [e for e in self.graph.edges_between(u, v) if line is None or e.line == line]
        if not edges:
            raise NetworkError(f"No connection between {src_name} and {dst_name}"
                               + (f" on {line}" if line else ""))
        for edge in edges:
            edge.distance = int(round(distance))
        return len(edges)
