"""Subway network management: station numbering, lines, and data updates."""

import difflib
import re
import unicodedata
from typing import Dict, List, Optional

from models import Edge, Graph


def _station_key(text):
    """Normalize a station name for lenient matching.

    Applies Unicode NFKC normalization, lower-cases, removes whitespace,
    and strips a trailing '站' or 'station' suffix.
    """
    key = unicodedata.normalize("NFKC", str(text)).strip().lower()
    key = "".join(key.split())
    key = key.replace("（", "(").replace("）", ")")
    for suffix in ("station", "站"):
        if key.endswith(suffix) and len(key) > len(suffix):
            key = key[: -len(suffix)]
            break
    return key


def _line_key(text):
    """Normalize a line name for lenient matching."""
    key = unicodedata.normalize("NFKC", str(text)).strip().lower()
    return re.sub(r"\s+", " ", key)


def _validate_distance(distance):
    """Ensure a distance is a non-negative integer number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Distance must be a number, got {distance!r}")
    if distance <= 0:
        raise ValueError(f"Distance must be positive, got {distance}")
    return int(round(distance))


class SubwayNetwork:
    """Holds the subway graph together with station/line lookups.

    Station numbers are assigned here (the Graph does not assign them).
    """

    def __init__(self, data=None):
        self.graph = Graph()
        self._name_to_number: Dict[str, int] = {}
        self._number_to_name: Dict[int, str] = {}
        self._line_stations: Dict[str, List[str]] = {}
        self._next_number = 0
        if data is not None:
            self._load(data)

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    def _load(self, data):
        """Populate the network from the parsed JSON dataset."""
        for item in data.get("stations", []):
            self.add_station(str(item["name"]), item.get("lines", []))
        for conn in data.get("connections", []):
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            distance = _validate_distance(conn["distance"])
            self.add_station(src, [line])
            self.add_station(dst, [line])
            self.graph.add_edge(
                Edge(self.number_of(src), self.number_of(dst), distance, line)
            )

    # ------------------------------------------------------------------
    # Station and line lookups
    # ------------------------------------------------------------------
    def add_station(self, name, lines=()):
        """Add a station (if new) and register it on the given lines.

        Returns:
            int: The station number.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("Station name cannot be empty")
        if name not in self._name_to_number:
            number = self._next_number
            self._next_number += 1
            self._name_to_number[name] = number
            self._number_to_name[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
        for line in lines:
            line = str(line).strip()
            if not line:
                continue
            current = self.graph.station_lines[name]
            if line not in current:
                current.append(line)
            stations = self._line_stations.setdefault(line, [])
            if name not in stations:
                stations.append(name)
        return self._name_to_number[name]

    def station_names(self):
        """Return all official station names."""
        return list(self._name_to_number.keys())

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self._name_to_number

    def number_of(self, name):
        """Return the station number for an exact station name.

        Raises:
            KeyError: If the station does not exist.
        """
        if name not in self._name_to_number:
            raise KeyError(f"Unknown station: {name}")
        return self._name_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        if number not in self._number_to_name:
            raise KeyError(f"Unknown station number: {number}")
        return self._number_to_name[number]

    def lines_of(self, name):
        """Return a copy of the list of lines a station belongs to."""
        return list(self.graph.station_lines.get(name, []))

    def line_names(self):
        """Return all line names known to the network."""
        return list(self._line_stations.keys())

    def stations_on_line(self, line):
        """Return the station names registered on a line."""
        return list(self._line_stations.get(line, []))

    def resolve_station(self, text):
        """Map user input to an official station name.

        Matching ignores case, whitespace, full/half-width differences and
        a trailing '站'/'station'.

        Returns:
            str or None: The official name, or None if not found.
        """
        if not isinstance(text, str):
            return None
        cleaned = text.strip()
        if not cleaned:
            return None
        if cleaned in self._name_to_number:
            return cleaned
        key = _station_key(cleaned)
        for name in self._name_to_number:
            if _station_key(name) == key:
                return name
        return None

    def suggest_stations(self, text, count=3):
        """Return up to ``count`` station names similar to ``text``."""
        keys = {}
        for name in self._name_to_number:
            keys.setdefault(_station_key(name), name)
        matches = difflib.get_close_matches(_station_key(text), list(keys.keys()), n=count, cutoff=0.5)
        return [keys[m] for m in matches]

    def resolve_line(self, text):
        """Map user input to an official line name, or None."""
        if not isinstance(text, str):
            return None
        key = _line_key(text)
        for line in self._line_stations:
            if _line_key(line) == key:
                return line
        return None

    def find_edges(self, a_name, b_name, line=None):
        """Return edges between two stations (optionally restricted to a line)."""
        na = self._name_to_number.get(a_name)
        nb = self._name_to_number.get(b_name)
        if na is None or nb is None:
            return []
        return [
            e for e in self.graph.adj(na)
            if e.other(na) == nb and (line is None or e.line == line)
        ]

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line, stations, distances):
        """Add a new line.

        Args:
            line: New line name.
            stations: Ordered list of station names along the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the line exists or inputs are inconsistent.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("Line name cannot be empty")
        if line in self._line_stations:
            raise ValueError(f"Line '{line}' already exists")
        stations = [str(s).strip() for s in stations]
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        if len(set(stations)) != len(stations):
            raise ValueError("Station names on a line must be unique")
        validated = [_validate_distance(d) for d in distances]
        for name in stations:
            self.add_station(name, [line])
        for i, dist in enumerate(validated):
            self.graph.add_edge(
                Edge(self.number_of(stations[i]), self.number_of(stations[i + 1]), dist, line)
            )

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or line affiliation.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        if name not in self._name_to_number:
            raise KeyError(f"Unknown station: {name}")
        if lines is not None:
            new_lines = [str(l).strip() for l in lines if str(l).strip()]
            for line in list(self.graph.station_lines[name]):
                stations = self._line_stations.get(line, [])
                if line not in new_lines and name in stations:
                    stations.remove(name)
            self.graph.station_lines[name] = []
            self.add_station(name, new_lines)
        if new_name is not None:
            new_name = str(new_name).strip()
            if new_name and new_name != name:
                if new_name in self._name_to_number:
                    raise ValueError(f"Station '{new_name}' already exists")
                number = self._name_to_number.pop(name)
                self._name_to_number[new_name] = number
                self._number_to_name[number] = new_name
                self.graph.station_lines[new_name] = self.graph.station_lines.pop(name)
                for stations in self._line_stations.values():
                    for i, station in enumerate(stations):
                        if station == name:
                            stations[i] = new_name

    def update_distance(self, a_name, b_name, distance, line=None):
        """Update the distance of the connection between two adjacent stations.

        Returns:
            int: Number of edges updated.

        Raises:
            KeyError: If no such connection exists.
        """
        edges = self.find_edges(a_name, b_name, line)
        if not edges:
            raise KeyError(f"No connection between '{a_name}' and '{b_name}'")
        value = _validate_distance(distance)
        for edge in edges:
            edge.distance = value
        return len(edges)
