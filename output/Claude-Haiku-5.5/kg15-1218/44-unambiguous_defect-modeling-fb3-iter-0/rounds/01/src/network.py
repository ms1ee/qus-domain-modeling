"""
Subway network model: builds the graph from the dataset and manages it.

Responsibilities:
  * station_to_number mapping and the station/line registries,
  * construction of the weighted undirected graph,
  * name standardization and lookup,
  * data update operations (adding lines, modifying stations, updating distances).
"""

import re
import unicodedata

from data_loader import DATA_FILE_PATH
from models import Edge, Graph, Line, SubwayDataError, StationNotFoundError


def _clean(value):
    """Return a stripped, non-empty string or raise ValueError."""
    text = str(value).strip() if value is not None else ""
    if not text:
        raise ValueError("empty name or identifier")
    return text


class SubwayNetwork:
    """
    The Beijing Subway network.

    Attributes:
        name: Human-readable network name.
        data_source_file: Path of the dataset this network was built from.
        version: Dataset version string.
        graph: The weighted undirected Graph (nodes are station numbers).
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
        lines: dict mapping line name -> Line.
        build_issues: Problems found while building from the dataset.
    """

    def __init__(self, data, data_source_file=DATA_FILE_PATH, name="Beijing Subway"):
        if not isinstance(data, dict):
            raise SubwayDataError("Subway data must be a dictionary")
        self.name = name
        self.data_source_file = data_source_file
        self.version = str(data.get("version", "1.0"))
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.lines = {}
        self.build_issues = []
        self._edge_index = {}   # (min number, max number, line) -> Edge
        self._next_station_number = 1
        self._build(data)

    # ------------------------------------------------------------------ build
    def _build(self, data):
        """Populate stations, lines and edges from the raw dataset."""
        stations = data.get("stations", [])
        connections = data.get("connections", [])
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise SubwayDataError("'stations' and 'connections' must be lists")

        for entry in stations:
            try:
                station_name = _clean(entry["name"])
                station_lines = entry.get("lines", [])
            except (KeyError, TypeError, AttributeError, ValueError) as exc:
                raise SubwayDataError(f"Malformed station entry {entry!r}: {exc}") from exc
            self._register_station(station_name)
            for line in station_lines:
                line_name = _clean(line)
                self.graph.add_station_line(station_name, line_name)
                self._ensure_line(line_name)

        for index, conn in enumerate(connections):
            try:
                src = _clean(conn["source"])
                dst = _clean(conn["dest"])
                distance = conn["distance"]
                line = _clean(conn["line"])
                self._add_connection(src, dst, distance, line)
            except (KeyError, TypeError, ValueError, SubwayDataError) as exc:
                self.build_issues.append(f"connection #{index}: {exc}")

    def _register_station(self, name):
        """Assign a station number to ``name`` if it has none yet."""
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = self._next_station_number
        self._next_station_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_node(number)
        self.graph.set_station_lines(name, [])
        return number

    def _ensure_line(self, line_name):
        """Return the Line object for ``line_name``, creating it if needed."""
        if line_name not in self.lines:
            self.lines[line_name] = Line(line_id=line_name, name=line_name)
        return self.lines[line_name]

    @staticmethod
    def _edge_key(a, b, line):
        return (min(a, b), max(a, b), line)

    def _add_connection(self, src_name, dst_name, distance, line):
        """Add one undirected connection between two stations on a line."""
        if src_name == dst_name:
            raise SubwayDataError(f"station '{src_name}' cannot connect to itself")
        a = self._register_station(src_name)
        b = self._register_station(dst_name)
        key = self._edge_key(a, b, line)
        if key in self._edge_index:
            raise SubwayDataError(f"duplicate connection {src_name} - {dst_name} on {line}")
        edge = Edge(a, b, distance, line)
        self.graph.add_edge(edge)
        self._edge_index[key] = edge
        for name in (src_name, dst_name):
            self.graph.add_station_line(name, line)
        sequence = self._ensure_line(line).station_sequence
        for name in (src_name, dst_name):
            if name not in sequence:
                sequence.append(name)
        return edge

    # ----------------------------------------------------------------- queries
    def station_names(self):
        """Return all station names in registration order."""
        return list(self.station_to_number)

    def has_station(self, name):
        """Return True if a station with exactly this name exists."""
        return name in self.station_to_number

    def get_station_number(self, name):
        """Return the number of a station, raising StationNotFoundError if absent."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def get_station_name(self, number):
        """Return the name of the station with the given number."""
        if number not in self.number_to_station:
            raise StationNotFoundError(f"No station with number {number}")
        return self.number_to_station[number]

    def station_lines(self, name):
        """Return the list of line names serving a station."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station is served by two or more lines."""
        return len(self.station_lines(name)) >= 2

    @staticmethod
    def _loose_key(text):
        """Normalized comparison key: width-folded, case-folded, no spaces/separators."""
        return re.sub(r"[\s_\-·]+", "", unicodedata.normalize("NFKC", text)).casefold()

    def standardize_station_name(self, raw):
        """
        Map user input to the official station name.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        if raw is None:
            return None
        cleaned = unicodedata.normalize("NFKC", str(raw)).strip()
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        key = self._loose_key(cleaned)
        for official in self.station_to_number:
            official_key = self._loose_key(official)
            if official_key == key or official_key == key + "站":
                return official
        return None

    def has_line(self, name):
        """Return True if a line with exactly this name exists."""
        return name in self.lines

    def line_names(self):
        """Return all line names in registration order."""
        return list(self.lines)

    def standardize_line_name(self, raw):
        """Return the official line name matching ``raw`` (case-insensitive), or None."""
        if raw is None:
            return None
        cleaned = " ".join(str(raw).split())
        if cleaned in self.lines:
            return cleaned
        for official in self.lines:
            if " ".join(official.split()).casefold() == cleaned.casefold():
                return official
        return None

    # ----------------------------------------------------------------- updates
    def add_line(self, line_name, station_names, distances):
        """
        Add a new line made of consecutive station pairs.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered list of station names (at least two).
                Unknown stations are created.
            distances: Meter distances between consecutive stations
                (length must be len(station_names) - 1).

        Returns:
            Line: The newly created line.
        """
        name = _clean(line_name)
        if name in self.lines:
            raise SubwayDataError(f"Line '{name}' already exists")
        names = [_clean(station) for station in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for value in distances:
            if float(value) <= 0:
                raise ValueError("Distances must be positive")
        for src, dst, value in zip(names, names[1:], distances):
            self._add_connection(src, dst, value, name)
        return self.lines[name]

    def modify_station(self, old_name, new_name=None, lines=None):
        """
        Rename a station and/or replace the lines serving it.

        Returns:
            str: The station's (possibly new) name.
        """
        number = self.get_station_number(old_name)
        target = old_name
        if new_name is not None:
            new_clean = _clean(new_name)
            if new_clean != old_name:
                if new_clean in self.station_to_number:
                    raise SubwayDataError(f"Station '{new_clean}' already exists")
                self.station_to_number[new_clean] = self.station_to_number.pop(old_name)
                self.number_to_station[number] = new_clean
                self.graph.station_lines[new_clean] = self.graph.station_lines.pop(old_name)
                for line in self.lines.values():
                    line.station_sequence = [new_clean if s == old_name else s
                                             for s in line.station_sequence]
                target = new_clean
        if lines is not None:
            cleaned = [_clean(line) for line in lines]
            for line in cleaned:
                if line not in self.lines:
                    raise SubwayDataError(f"Unknown line '{line}'")
            self.graph.set_station_lines(target, cleaned)
        return target

    def update_distance(self, name_a, name_b, distance, line=None):
        """
        Update the distance between two directly connected stations.

        Returns:
            int: Number of connections updated.
        """
        a = self.get_station_number(name_a)
        b = self.get_station_number(name_b)
        value = float(distance)
        if value <= 0:
            raise ValueError("Distance must be positive")
        low, high = min(a, b), max(a, b)
        matches = [edge for key, edge in self._edge_index.items()
                   if key[0] == low and key[1] == high and (line is None or key[2] == line)]
        if not matches:
            raise SubwayDataError(f"No connection between '{name_a}' and '{name_b}'")
        for edge in matches:
            edge.distance = value
        return len(matches)

    def __repr__(self):
        return (f"SubwayNetwork(name={self.name!r}, stations={len(self.station_to_number)}, "
                f"lines={len(self.lines)}, edges={self.graph.edge_count})")
