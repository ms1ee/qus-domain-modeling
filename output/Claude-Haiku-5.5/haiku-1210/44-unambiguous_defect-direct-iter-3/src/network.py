"""Subway network model: stations, lines, connections and data management.

This module maps official station names to integer station numbers, builds
the weighted undirected ``Graph`` used by the path search, and offers
update operations (adding lines, renaming/modifying stations, updating
distances).
"""

import re
from typing import Optional

from data_loader import load_subway_data
from models import Edge, Graph

STATION_SUFFIX = "站"

# Canonical line name -> accepted spellings (normalised when matching).
LINE_ALIASES = {
    "Line 1": ("Line 1", "1号线", "1"),
    "Line 2": ("Line 2", "2号线", "2"),
    "Line 4": ("Line 4", "4号线", "4"),
    "Line 5": ("Line 5", "5号线", "5"),
    "Line 6": ("Line 6", "6号线", "6"),
    "Line 8": ("Line 8", "8号线", "8"),
    "Line 10": ("Line 10", "10号线", "10"),
    "Line 13": ("Line 13", "13号线", "13"),
    "Line 14": ("Line 14", "14号线", "14"),
    "Line 15": ("Line 15", "15号线", "15"),
    "Changping Line": ("Changping Line", "昌平线"),
    "Yizhuang Line": ("Yizhuang Line", "亦庄线"),
    "Fangshan Line": ("Fangshan Line", "房山线"),
    "Airport Line": ("Airport Line", "机场线"),
}


def normalize_line_key(name) -> str:
    """Normalise a line name for case/space-insensitive comparison."""
    return re.sub(r"\s+", "", str(name)).casefold()


_LINE_LOOKUP = {
    normalize_line_key(alias): canonical
    for canonical, aliases in LINE_ALIASES.items()
    for alias in aliases
}


def canonical_line_name(name) -> str:
    """Return the canonical name of a line, or the stripped input if unknown."""
    raw = str(name).strip()
    return _LINE_LOOKUP.get(normalize_line_key(raw), raw)


def normalize_station_key(name) -> str:
    """Normalise a station name for comparison (drops whitespace, case-folds)."""
    return re.sub(r"\s+", "", str(name)).casefold()


def _is_positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class UnknownStationError(ValueError):
    """Raised when a station name cannot be matched to an official station."""


class SubwayNetwork:
    """In-memory model of the subway network.

    Attributes:
        graph: ``Graph`` whose vertices are station numbers.
        station_to_number: official station name -> station number.
        number_to_name: station number -> official station name.
        declared_station_names: names listed in the dataset's station section.
        connections: list of dicts with keys source, dest, distance, line.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data()
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self.declared_station_names = set()
        self.connections = []
        self._next_number = 0
        self._exact_index = {}
        self._alias_index = {}
        self._build(data)

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _build(self, data):
        for station in data.get("stations", []):
            name = str(station["name"]).strip()
            self.declared_station_names.add(name)
            self._register_station(name, station.get("lines", []))
        for conn in data.get("connections", []):
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            if src not in self.station_to_number:
                self._register_station(src, [])
            if dst not in self.station_to_number:
                self._register_station(dst, [])
            self._add_connection(src, dst, conn["distance"], conn["line"])

    def _register_station(self, name, lines):
        """Create a station (or merge lines into an existing one)."""
        if name in self.station_to_number:
            merged = list(self.station_lines.get(name, [])) + list(lines)
            self._set_lines(name, merged)
            return
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_name[number] = name
        self.graph.add_node(number)
        self._set_lines(name, lines)
        self._index_station(name)

    def _set_lines(self, name, lines):
        """Store the de-duplicated canonical line list of a station."""
        unique = []
        for line in lines:
            canonical = canonical_line_name(line)
            if canonical and canonical not in unique:
                unique.append(canonical)
        self.graph.set_station_lines(name, unique)

    def _index_station(self, name):
        key = normalize_station_key(name)
        self._exact_index[key] = name
        if key.endswith(STATION_SUFFIX) and len(key) > 1:
            self._alias_index.setdefault(key[:-1], name)

    def _rebuild_index(self):
        self._exact_index = {}
        self._alias_index = {}
        for name in self.station_to_number:
            self._index_station(name)

    def _add_connection(self, src, dst, distance, line):
        """Add a connection between two registered stations."""
        u = self.station_to_number[src]
        v = self.station_to_number[dst]
        canonical = canonical_line_name(line)
        self.graph.add_edge(Edge(u, v, distance, canonical))
        self.connections.append(
            {"source": src, "dest": dst, "distance": distance, "line": canonical}
        )

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def station_lines(self):
        """dict mapping station name to the list of lines serving it."""
        return self.graph.station_lines

    def standardize_station_name(self, raw_name) -> Optional[str]:
        """Map user input to the official station name.

        Accepts whitespace/case variants and names with or without the
        trailing "站" (station) suffix. Returns None if no station matches.
        """
        key = normalize_station_key(raw_name)
        if not key:
            return None
        candidates = [key]
        if key.endswith(STATION_SUFFIX) and len(key) > len(STATION_SUFFIX):
            candidates.append(key[: -len(STATION_SUFFIX)])
        for candidate in candidates:
            if candidate in self._exact_index:
                return self._exact_index[candidate]
        for candidate in candidates:
            if candidate in self._alias_index:
                return self._alias_index[candidate]
        return None

    def get_station_number(self, name) -> int:
        """Return the station number for a (possibly non-standard) name.

        Raises:
            UnknownStationError: If the station does not exist.
        """
        canonical = self.standardize_station_name(name)
        if canonical is None:
            raise UnknownStationError(f"Station '{name}' does not exist")
        return self.station_to_number[canonical]

    def station_name(self, number) -> str:
        """Return the official name of a station number."""
        return self.number_to_name[number]

    def line_names(self):
        """Return a sorted list of all line names in the network."""
        names = set()
        for lines in self.station_lines.values():
            names.update(lines)
        for conn in self.connections:
            names.add(conn["line"])
        return sorted(names)

    def standardize_line_name(self, raw_name) -> Optional[str]:
        """Map user input (e.g. "Line 1", "1号线", "1") to a known line name."""
        canonical = canonical_line_name(raw_name)
        names = self.line_names()
        if canonical in names:
            return canonical
        key = normalize_line_key(raw_name)
        for name in names:
            if normalize_line_key(name) == key:
                return name
        return None

    def stations_on_line(self, line):
        """Return the names of stations served by ``line``."""
        canonical = canonical_line_name(line)
        return [name for name, lines in self.station_lines.items() if canonical in lines]

    def transfer_stations(self):
        """Return names of interchange stations (served by more than one line)."""
        return [name for name, lines in self.station_lines.items() if len(lines) > 1]

    # ------------------------------------------------------------------
    # Data update mechanisms
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line through an ordered list of stations.

        Unknown stations are created; known stations gain the new line.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line (at least 2).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        line = canonical_line_name(line_name)
        if not line:
            raise ValueError("line name must not be empty")
        if line in self.line_names():
            raise ValueError(f"line '{line}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        for distance in distances:
            if not _is_positive_int(distance):
                raise ValueError(f"distance must be a positive integer, got {distance!r}")

        resolved = []
        for raw in station_names:
            canonical = self.standardize_station_name(raw)
            resolved.append(canonical if canonical is not None else str(raw).strip())
        if len(set(resolved)) != len(resolved):
            raise ValueError("a line cannot visit the same station twice")

        for name in resolved:
            self._register_station(name, [line])
        for i, distance in enumerate(distances):
            self._add_connection(resolved[i], resolved[i + 1], distance, line)

    def update_station(self, old_name, new_name=None, lines=None) -> str:
        """Rename a station and/or replace its line list.

        Returns:
            The official name of the station after the update.

        Raises:
            UnknownStationError: If ``old_name`` does not exist.
            ValueError: If the new name is empty or already in use.
        """
        old = self.standardize_station_name(old_name)
        if old is None:
            raise UnknownStationError(f"Station '{old_name}' does not exist")
        current = old
        if new_name is not None:
            new = str(new_name).strip()
            if not new:
                raise ValueError("new station name must not be empty")
            if new != old and self.standardize_station_name(new) is not None:
                raise ValueError(f"station '{new}' already exists")
            if new != old:
                number = self.station_to_number.pop(old)
                self.station_to_number[new] = number
                self.number_to_name[number] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(old)
                if old in self.declared_station_names:
                    self.declared_station_names.discard(old)
                    self.declared_station_names.add(new)
                for conn in self.connections:
                    if conn["source"] == old:
                        conn["source"] = new
                    if conn["dest"] == old:
                        conn["dest"] = new
                self._rebuild_index()
                current = new
        if lines is not None:
            self._set_lines(current, list(lines))
        return current

    def update_distance(self, station_a, station_b, distance, line=None) -> int:
        """Update the distance of the direct connection(s) between two stations.

        Args:
            station_a: First station name (any accepted spelling).
            station_b: Second station name.
            distance: New distance in meters (positive integer).
            line: Optionally restrict the update to one line.

        Returns:
            The number of connections updated.

        Raises:
            UnknownStationError: If a station does not exist.
            ValueError: If the distance is invalid or no connection exists.
        """
        if not _is_positive_int(distance):
            raise ValueError(f"distance must be a positive integer, got {distance!r}")
        name_a = self.standardize_station_name(station_a)
        name_b = self.standardize_station_name(station_b)
        if name_a is None:
            raise UnknownStationError(f"Station '{station_a}' does not exist")
        if name_b is None:
            raise UnknownStationError(f"Station '{station_b}' does not exist")
        line_key = canonical_line_name(line) if line else None
        u = self.station_to_number[name_a]
        v = self.station_to_number[name_b]
        edges = [
            edge for edge in self.graph.edges_between(u, v)
            if line_key is None or edge.line == line_key
        ]
        if not edges:
            raise ValueError(f"no direct connection between '{name_a}' and '{name_b}'")
        for edge in edges:
            edge.distance = distance
        for conn in self.connections:
            same_pair = {conn["source"], conn["dest"]} == {name_a, name_b}
            if same_pair and (line_key is None or conn["line"] == line_key):
                conn["distance"] = distance
        return len(edges)
