"""Subway network modelling: station/line registry and name resolution.

This module builds the weighted directed Graph from the raw dataset, assigns
station numbers, keeps the station_to_number mapping, and performs station and
line name standardisation (with nearest-match fallback for unknown names).
"""

import difflib
import re
from typing import Dict, List

from models import Edge, Graph


class NetworkError(Exception):
    """Base class for network / name-resolution errors."""


class StationNotFoundError(NetworkError):
    """Raised when a station name cannot be resolved to any known station."""


class LineNotFoundError(NetworkError):
    """Raised when a line name cannot be resolved to any known line."""


_WHITESPACE_RE = re.compile(r"\s+")
_STATION_SUFFIX_RE = re.compile(r"站$")


def normalize_name(name):
    """Normalise a station or line name for lenient comparison.

    Removes whitespace, lowercases, unifies full-width brackets and strips a
    trailing Chinese "站" suffix.
    """
    text = _WHITESPACE_RE.sub("", str(name)).lower()
    text = text.replace("（", "(").replace("）", ")")
    text = _STATION_SUFFIX_RE.sub("", text)
    return text


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        graph: the weighted directed Graph (vertices are station numbers).
        station_to_number: dict mapping official station name -> station number.
        number_to_station: dict mapping station number -> official station name.
        line_stations: dict mapping line name -> list of station names on that line.
    """

    def __init__(self, data):
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.line_stations: Dict[str, List[str]] = {}
        self._lines_by_station: Dict[str, List[str]] = {}
        self._normalized_index: Dict[str, str] = {}
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _ensure_station(self, name, lines=()):
        """Register a station (if new) and attach the given lines to it.

        Returns:
            int: the station number of the station.
        """
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self._lines_by_station[name] = []
            self._normalized_index.setdefault(normalize_name(name), name)
        for line in lines:
            if line not in self._lines_by_station[name]:
                self._lines_by_station[name].append(line)
            stations_on_line = self.line_stations.setdefault(line, [])
            if name not in stations_on_line:
                stations_on_line.append(name)
        return self.station_to_number[name]

    def _build(self, data):
        """Build stations, station registry and directed edges from raw data."""
        for station in data.get("stations", []):
            name = str(station["name"]).strip()
            lines = [str(x).strip() for x in station.get("lines", [])]
            self._ensure_station(name, lines)

        for conn in data.get("connections", []):
            source_name = str(conn["source"]).strip()
            dest_name = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            source = self._ensure_station(source_name, [line])
            dest = self._ensure_station(dest_name, [line])
            self.graph.add_edge(Edge(source, dest, conn["distance"], line))

        for number in self.number_to_station:
            self.graph.add_vertex(number)
        for name, lines in self._lines_by_station.items():
            self.graph.set_station_lines(name, lines)

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def number_of(self, station_name):
        """Return the station number of an official station name."""
        return self.station_to_number[station_name]

    def name_of(self, station_number):
        """Return the official station name of a station number."""
        return self.number_to_station[station_number]

    def station_names(self):
        """Return all official station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def lines_of(self, station_name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(station_name)

    def all_lines(self):
        """Return all line names, sorted alphabetically."""
        return sorted(self.line_stations.keys())

    def resolve_station(self, query, role="Starting"):
        """Standardise a user-entered station name.

        Resolution order: exact official name, normalised match, then the
        nearest official name by string similarity.

        Args:
            query: the name entered by the user.
            role: "Starting" or "Ending", used in the error message.

        Returns:
            str: the official station name.

        Raises:
            StationNotFoundError: if no reasonable match exists.
        """
        text = (query or "").strip()
        if not text:
            raise StationNotFoundError(f"{role} station name is empty, please enter a station name")
        if text in self.station_to_number:
            return text
        normalized = normalize_name(text)
        if normalized in self._normalized_index:
            return self._normalized_index[normalized]
        matches = difflib.get_close_matches(normalized, list(self._normalized_index.keys()),
                                            n=1, cutoff=0.6)
        if matches:
            return self._normalized_index[matches[0]]
        raise StationNotFoundError(
            f"{role} station '{text}' does not exist, please check the station name")

    def resolve_line(self, query):
        """Standardise a user-entered line name.

        Raises:
            LineNotFoundError: if the line is unknown.
        """
        text = (query or "").strip()
        if text in self.line_stations:
            return text
        normalized = normalize_name(text)
        for line in self.line_stations:
            if normalize_name(line) == normalized:
                return line
        raise LineNotFoundError(f"Line '{text}' does not exist in the subway network")
