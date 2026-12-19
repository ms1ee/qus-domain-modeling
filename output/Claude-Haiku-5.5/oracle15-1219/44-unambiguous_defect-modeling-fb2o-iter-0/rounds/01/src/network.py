"""Construction and lookup of the Beijing Subway network.

``SubwayNetwork`` assigns station numbers, maintains the station/line
registries, builds the weighted ``Graph`` and provides standardized
station name lookup for user input.
"""

import difflib
import re
import unicodedata

from data_loader import DataLoadError
from models import Edge, Graph, Line, Station


def normalize_name(name):
    """Return a canonical form of a station or line name for comparison.

    The normalization applies NFKC unicode folding, case folding, removal of
    whitespace and of a trailing Chinese "station" suffix (站).
    """
    text = unicodedata.normalize("NFKC", str(name)).strip().casefold()
    text = re.sub(r"\s+", "", text)
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """The subway network: stations, lines, connections and the graph model.

    Attributes:
        graph: The weighted undirected Graph (station numbers as nodes).
        stations: Mapping of station name to Station.
        station_to_number: Mapping of station name to station number.
        number_to_station: Mapping of station number to Station.
        lines: Mapping of line name to Line.
        line_stations: Mapping of line name to station names served by that line.
        connections: Raw connection records that were added to the network.
        skipped_connections: Connection records rejected while building the network.
    """

    def __init__(self, name="Beijing Subway", source_file="", version="1.0"):
        self.name = name
        self.source_file = source_file
        self.version = version
        self.graph = Graph()
        self.stations = {}
        self.station_to_number = {}
        self.number_to_station = {}
        self.lines = {}
        self.line_stations = {}
        self.connections = []
        self.skipped_connections = []
        self._next_number = 1

    @classmethod
    def from_data(cls, data, source_file=""):
        """Build a network from the dict produced by ``data_loader.load_subway_data``.

        Connections with invalid distances are skipped and recorded in
        ``skipped_connections``; they are reported by the integrity checker.

        Raises:
            DataLoadError: If the stations or connections are structurally malformed.
        """
        network = cls(source_file=source_file)
        try:
            for item in data.get("stations", []):
                network.add_station(item["name"], item.get("lines", []))
            for item in data.get("connections", []):
                try:
                    network.add_connection(item["source"], item["dest"], item["distance"], item["line"])
                except ValueError:
                    network.skipped_connections.append(item)
        except (KeyError, TypeError, ValueError) as exc:
            raise DataLoadError(f"Malformed subway data: {exc}") from exc
        return network

    def add_station(self, name, lines=()):
        """Add a station (or merge new lines into an existing station).

        Returns:
            int: The station number of the station.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("Station name cannot be empty")
        if name not in self.stations:
            number = self._next_number
            self._next_number += 1
            station = Station(station_id=f"BJ{number:04d}", name=name, number=number)
            self.stations[name] = station
            self.station_to_number[name] = number
            self.number_to_station[number] = station
            self.graph.add_node(number)
            self.graph.set_station_lines(name, [])

        station = self.stations[name]
        current = list(self.graph.station_lines.get(name, []))
        for line in lines:
            line = str(line).strip()
            if not line:
                continue
            self._ensure_line(line)
            if line not in current:
                current.append(line)
            if name not in self.line_stations[line]:
                self.line_stations[line].append(name)
        self.graph.set_station_lines(name, current)
        station.is_transfer_station = len(current) > 1
        return station.number

    def add_connection(self, source, dest, distance, line):
        """Add an undirected connection between two stations.

        Missing stations are created and assigned to the connection's line.

        Raises:
            ValueError: If the distance is not a positive number or the line is empty.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError(f"Invalid distance {distance!r}")
        if distance <= 0:
            raise ValueError(f"Non-positive distance {distance!r}")
        source = str(source).strip()
        dest = str(dest).strip()
        line = str(line).strip()
        if not line:
            raise ValueError("Connection line cannot be empty")
        for name in (source, dest):
            if name not in self.stations:
                self.add_station(name, [line])
        source_no = self.station_to_number[source]
        dest_no = self.station_to_number[dest]
        self.graph.add_edge(Edge(source_no, dest_no, distance, line))
        self.connections.append({"source": source, "dest": dest, "distance": distance, "line": line})
        return None

    def _ensure_line(self, line):
        """Register a line if it is not yet known."""
        if line not in self.lines:
            self.lines[line] = Line(name=line, code=line.upper().replace(" ", "_"))
            self.line_stations[line] = []

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.stations

    def resolve_station_name(self, name):
        """Standardize user input to an official station name.

        Returns:
            str or None: The official station name, or None if no station matches.
        """
        if name is None:
            return None
        raw = str(name).strip()
        if raw in self.stations:
            return raw
        key = normalize_name(raw)
        for official in self.stations:
            if normalize_name(official) == key:
                return official
        return None

    def resolve_line_name(self, name):
        """Standardize user input to an official line name, or return None."""
        if not name:
            return None
        raw = str(name).strip()
        if raw in self.lines:
            return raw
        key = normalize_name(raw)
        for line in self.lines:
            if normalize_name(line) == key:
                return line
        return None

    def suggest_stations(self, name, limit=5):
        """Return up to ``limit`` station names similar to the given input."""
        return difflib.get_close_matches(str(name).strip(), list(self.stations), n=limit, cutoff=0.5)

    def number_of(self, name):
        """Station number of a station name (exact match required)."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Station name of a station number."""
        return self.number_to_station[number].name

    def lines_of(self, name):
        """List of lines served by a station."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station is an interchange of two or more lines."""
        station = self.stations.get(name)
        return bool(station and station.is_transfer_station)

    def station_names(self):
        """Sorted list of all station names."""
        return sorted(self.stations)

    def line_names(self):
        """Sorted list of all line names."""
        return sorted(self.lines)
