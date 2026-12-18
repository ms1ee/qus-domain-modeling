"""Subway network model: station lookup, line information and data updates."""

import difflib
import json
import re
import unicodedata
from dataclasses import dataclass

from models import Edge, Graph

# Minimum difflib similarity for matching an unknown station name to the nearest station.
MATCH_CUTOFF = 0.5


class SubwayNetworkError(Exception):
    """Base class for network errors."""


class StationNotFoundError(SubwayNetworkError):
    """Raised when a station cannot be found or matched."""


class NetworkUpdateError(SubwayNetworkError):
    """Raised when a data update request is invalid."""


@dataclass(frozen=True)
class StationMatch:
    """Result of resolving a user-supplied station name.

    Attributes:
        query: the text supplied by the user.
        name: official station name.
        number: station number in the graph.
        exact: True if the query matched an official name (after normalization).
    """

    query: str
    name: str
    number: int
    exact: bool


def normalize_station_name(name):
    """Normalize a station name for matching (full-width to ASCII, no spaces, case-folded,
    trailing '站' removed)."""
    text = unicodedata.normalize("NFKC", str(name)).strip()
    text = re.sub(r"\s+", "", text).casefold()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def _validate_distance(distance):
    """Ensure a distance is a positive number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise NetworkUpdateError("Distance must be a number")
    if distance <= 0:
        raise NetworkUpdateError("Distance must be positive")


class SubwayNetwork:
    """Subway network built from the dataset.

    Attributes:
        graph: models.Graph with numbered stations and directed edges.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        line_stations: dict line name -> ordered list of station names.
    """

    def __init__(self, data):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self._name_keys = {}
        self._build(data)

    # ------------------------------------------------------------------ build
    def _build(self, data):
        """Populate the graph from the loaded dataset."""
        for station in data.get("stations", []):
            self._add_station(station["name"].strip(), station.get("lines", []))

        for conn in data.get("connections", []):
            source = conn["source"].strip()
            dest = conn["dest"].strip()
            line = conn["line"].strip()
            src_num = self._add_station(source, [line])
            dst_num = self._add_station(dest, [line])
            self._add_line_station(line, source)
            self._add_line_station(line, dest)
            self.graph.add_edge(Edge(src_num, dst_num, int(round(conn["distance"])), line))

    def _add_station(self, name, lines=()):
        """Add a station if needed, register its lines and return its number."""
        if name in self.station_to_number:
            number = self.station_to_number[name]
        else:
            number = len(self.number_to_station)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
            self._name_keys.setdefault(normalize_station_name(name), name)
        for line in lines:
            self._register_line(name, line)
        return number

    def _register_line(self, station_name, line):
        """Record that a station is served by a line (no duplicates)."""
        lines = self.graph.station_lines.setdefault(station_name, [])
        if line not in lines:
            lines.append(line)

    def _add_line_station(self, line, station_name):
        """Record a station as part of a line's ordered station list."""
        stations = self.line_stations.setdefault(line, [])
        if station_name not in stations:
            stations.append(station_name)

    def _rebuild_name_keys(self):
        """Rebuild the normalized-name lookup table."""
        self._name_keys = {}
        for name in self.station_to_number:
            self._name_keys.setdefault(normalize_station_name(name), name)

    # ---------------------------------------------------------------- queries
    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number of an exact station name."""
        try:
            return self.station_to_number[name]
        except KeyError:
            raise StationNotFoundError(f"Station '{name}' does not exist") from None

    def name_of(self, number):
        """Return the station name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def all_stations(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def all_lines(self):
        """Return all line names sorted alphabetically."""
        return sorted(self.line_stations)

    def transfer_stations(self):
        """Return the names of stations served by more than one line."""
        return sorted(n for n in self.station_to_number if len(self.lines_of(n)) > 1)

    def resolve_station(self, query):
        """Standardize a user-supplied station name.

        Exact and normalized matches are returned directly. Unknown names are
        matched to the most similar official station name.

        Returns:
            StationMatch

        Raises:
            StationNotFoundError: if the name is empty or no station is similar enough.
        """
        text = "" if query is None else str(query).strip()
        if not text:
            raise StationNotFoundError("Station name cannot be empty")
        if text in self.station_to_number:
            return StationMatch(text, text, self.station_to_number[text], True)

        key = normalize_station_name(text)
        official = self._name_keys.get(key)
        if official is not None:
            return StationMatch(text, official, self.station_to_number[official], True)

        candidates = difflib.get_close_matches(key, list(self._name_keys), n=1, cutoff=MATCH_CUTOFF)
        if not candidates:
            raise StationNotFoundError(f"Station '{text}' does not exist")
        official = self._name_keys[candidates[0]]
        return StationMatch(text, official, self.station_to_number[official], False)

    # ---------------------------------------------------------- data updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line as a chain of stations with bidirectional connections.

        Args:
            line_name: name of the new line.
            station_names: ordered station names; missing stations are created.
            distances: distance in meters between consecutive stations.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise NetworkUpdateError("Line name cannot be empty")
        if line_name in self.line_stations:
            raise NetworkUpdateError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise NetworkUpdateError("A line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise NetworkUpdateError("One distance is required for each pair of consecutive stations")
        for a, b in zip(names, names[1:]):
            if a == b:
                raise NetworkUpdateError(f"Consecutive stations cannot be the same: '{a}'")
        for distance in distances:
            _validate_distance(distance)

        numbers = [self._add_station(name, [line_name]) for name in names]
        for i, distance in enumerate(distances):
            a, b = numbers[i], numbers[i + 1]
            self.graph.add_edge(Edge(a, b, int(round(distance)), line_name))
            self.graph.add_edge(Edge(b, a, int(round(distance)), line_name))

        ordered = []
        for number in numbers:
            name = self.name_of(number)
            if name not in ordered:
                ordered.append(name)
        self.line_stations[line_name] = ordered

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its served lines.

        Returns:
            str: the (possibly new) official station name.
        """
        number = self.number_of(name)
        current = name
        if new_name is not None:
            new_name = new_name.strip()
            if not new_name:
                raise NetworkUpdateError("New station name cannot be empty")
            if new_name != name:
                if new_name in self.station_to_number:
                    raise NetworkUpdateError(f"Station '{new_name}' already exists")
                del self.station_to_number[name]
                self.station_to_number[new_name] = number
                self.number_to_station[number] = new_name
                self.graph.station_lines[new_name] = self.graph.station_lines.pop(name, [])
                for line, stations in self.line_stations.items():
                    self.line_stations[line] = [new_name if s == name else s for s in stations]
                self._rebuild_name_keys()
                current = new_name
        if lines is not None:
            self.graph.set_station_lines(current, list(dict.fromkeys(lines)))
        return current

    def update_distance(self, source_name, dest_name, distance):
        """Update the distance between two adjacent stations (both directions).

        Returns:
            int: number of connections updated.
        """
        _validate_distance(distance)
        a = self.number_of(source_name)
        b = self.number_of(dest_name)
        count = self.graph.set_edge_distance(a, b, int(round(distance)), both_directions=True)
        if count == 0:
            raise NetworkUpdateError(f"No connection between '{source_name}' and '{dest_name}'")
        return count

    def to_data(self):
        """Export the current network in the same structure as subway_data.json."""
        stations = [
            {"name": self.number_to_station[n], "lines": self.lines_of(self.number_to_station[n])}
            for n in sorted(self.number_to_station)
        ]
        connections = [
            {
                "source": self.name_of(edge.source),
                "dest": self.name_of(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    def save_to_file(self, path):
        """Write the current network data to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_data(), handle, ensure_ascii=False, indent=2)
