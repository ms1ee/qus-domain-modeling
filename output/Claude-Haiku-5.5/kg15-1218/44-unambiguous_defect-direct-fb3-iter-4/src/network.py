"""Subway network modelling and data management.

``SubwayNetwork`` builds the weighted undirected graph from the dataset,
assigns station numbers, resolves user-entered station names, and supports
data updates (adding lines, modifying station lines, updating distances).
"""

import json
import re

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

_SPACE_RE = re.compile(r"[\s\u3000]+")


class UnknownStationError(ValueError):
    """Raised when a station name cannot be found in the network."""


def _normalize_name(name):
    """Normalise a station name for lenient matching.

    Removes whitespace, lower-cases the text and strips a trailing "station"
    suffix (the Chinese character for station).
    """
    text = _SPACE_RE.sub("", str(name)).lower()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def _validate_distance(value):
    """Return ``value`` as a positive integer number of meters or raise ValueError."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Distance must be an integer number of meters")
    if value <= 0:
        raise ValueError("Distance must be a positive number of meters")
    return value


class SubwayNetwork:
    """Subway network model.

    Attributes:
        station_to_number: Mapping of station name to station number.
        number_to_station: Mapping of station number to station name.
        station_lines: Mapping of station name to its list of lines (shared
            with ``graph.station_lines``).
        connections: List of connection dictionaries (source, dest, distance, line).
        graph: The weighted undirected ``models.Graph``.
        invalid_entries: Human-readable descriptions of dataset entries that
            could not be loaded into the graph.
    """

    def __init__(self, data=None, path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(path)
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.station_lines = self.graph.station_lines
        self.connections = []
        self.invalid_entries = []
        self._declared = set()
        self._normalized = {}
        self._build(data)

    # ------------------------------------------------------------------ build
    def _build(self, data):
        """Populate stations and edges from the raw dataset."""
        for index, item in enumerate(data.get("stations", [])):
            if not isinstance(item, dict):
                self.invalid_entries.append(f"Station entry #{index} is not an object")
                continue
            name = str(item.get("name", "")).strip()
            if not name:
                self.invalid_entries.append(f"Station entry #{index} has no name")
                continue
            lines = [str(x).strip() for x in item.get("lines", []) if str(x).strip()]
            self._declared.add(name)
            self._register_station(name, lines)

        for index, conn in enumerate(data.get("connections", [])):
            if not isinstance(conn, dict):
                self.invalid_entries.append(f"Connection #{index} is not an object")
                continue
            source = str(conn.get("source", "")).strip()
            dest = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            raw_distance = conn.get("distance")
            if not source or not dest:
                self.invalid_entries.append(f"Connection #{index} is missing source or dest")
                self.connections.append({"source": source, "dest": dest,
                                         "distance": raw_distance, "line": line})
                continue
            self.connections.append({"source": source, "dest": dest,
                                     "distance": raw_distance, "line": line})
            try:
                distance = _validate_distance(raw_distance)
            except ValueError as exc:
                self.invalid_entries.append(
                    f"Connection #{index} ({source} - {dest}): {exc}")
                continue
            self._register_station(source)
            self._register_station(dest)
            self._add_edge(source, dest, distance, line)

    def _register_station(self, name, lines=None):
        """Register a station (assigning a number if new) and return its number."""
        if name in self.station_to_number:
            if lines:
                current = self.station_lines[name]
                merged = current + [line for line in lines if line not in current]
                self.graph.set_station_lines(name, merged)
            return self.station_to_number[name]

        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, lines or [])
        self._normalized.setdefault(_normalize_name(name), name)
        return number

    def _add_edge(self, source, dest, distance, line):
        """Create an undirected graph edge between two registered stations."""
        a = self.station_to_number[source]
        b = self.station_to_number[dest]
        self.graph.add_edge(Edge(a, b, distance, line))

    # ---------------------------------------------------------------- queries
    def has_station(self, name):
        """Return True if ``name`` is a station in the network."""
        return name in self.station_to_number

    def is_declared(self, name):
        """Return True if ``name`` appears in the dataset's station list."""
        return name in self._declared

    def undeclared_stations(self):
        """Return sorted names used by connections but missing from the station list."""
        return sorted(name for name in self.station_to_number if name not in self._declared)

    def number_of(self, name):
        """Return the station number of ``name``.

        Raises:
            UnknownStationError: If the station does not exist.
        """
        if name not in self.station_to_number:
            raise UnknownStationError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def get_lines(self, name):
        """Return a copy of the lines served by a station."""
        return list(self.station_lines.get(name, []))

    def resolve_station(self, raw):
        """Map user input to the official station name.

        Matching ignores surrounding whitespace, inner spaces, letter case and
        a trailing station suffix.

        Raises:
            UnknownStationError: If no station matches.
        """
        if not isinstance(raw, str):
            raise UnknownStationError(str(raw))
        text = raw.strip()
        if text in self.station_to_number:
            return text
        key = _normalize_name(text)
        if key in self._normalized:
            return self._normalized[key]
        raise UnknownStationError(text)

    def stations(self):
        """Return the sorted list of station names."""
        return sorted(self.station_to_number)

    def all_lines(self):
        """Return the sorted list of all line names in the network."""
        lines = set()
        for station_lines in self.station_lines.values():
            lines.update(station_lines)
        for conn in self.connections:
            if conn.get("line"):
                lines.add(conn["line"])
        return sorted(lines)

    def transfer_stations(self):
        """Return sorted names of stations served by more than one line."""
        return sorted(name for name, lines in self.station_lines.items() if len(lines) > 1)

    def line_stations(self, line):
        """Return sorted names of stations served by ``line``."""
        return sorted(name for name, lines in self.station_lines.items() if line in lines)

    def connection_count(self):
        return len(self.connections)

    # ----------------------------------------------------------------- update
    def add_line(self, line, station_names, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line: Name of the new line.
            station_names: Ordered list of station names on the line. Unknown
                stations are created; existing ones gain the new line.
            distances: Distances in meters between consecutive stations
                (length ``len(station_names) - 1``).

        Raises:
            ValueError: If the line already exists or the input is invalid.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.all_lines():
            raise ValueError(f"Line '{line}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("Station names must not be empty")
        if len(set(names)) != len(names):
            raise ValueError("Station names on a line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("Expected one distance per consecutive station pair")
        validated = [_validate_distance(d) for d in distances]

        for name in names:
            if name not in self.station_to_number:
                self._register_station(name, [line])
                self._declared.add(name)
            elif line not in self.station_lines[name]:
                self.graph.set_station_lines(name, self.station_lines[name] + [line])

        for i, distance in enumerate(validated):
            source, dest = names[i], names[i + 1]
            self.connections.append({"source": source, "dest": dest,
                                     "distance": distance, "line": line})
            self._add_edge(source, dest, distance, line)

    def set_station_lines(self, name, lines):
        """Replace the line affiliation of an existing station.

        Raises:
            UnknownStationError: If the station does not exist.
        """
        if name not in self.station_to_number:
            raise UnknownStationError(f"Station '{name}' does not exist")
        cleaned = []
        for line in lines:
            text = str(line).strip()
            if text and text not in cleaned:
                cleaned.append(text)
        self.graph.set_station_lines(name, cleaned)

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two directly connected stations.

        Args:
            source: Name of one station.
            dest: Name of the adjacent station.
            distance: New distance in meters (positive integer).
            line: Optionally restrict the update to segments of this line.

        Returns:
            int: Number of graph edges updated.

        Raises:
            UnknownStationError: If a station does not exist.
            ValueError: If the distance is invalid or no matching connection exists.
        """
        a = self.number_of(source)
        b = self.number_of(dest)
        value = _validate_distance(distance)
        edges = self.graph.find_edges(a, b)
        if line is not None:
            edges = [edge for edge in edges if edge.line == line]
        if not edges:
            raise ValueError(f"No connection between '{source}' and '{dest}'")
        for edge in edges:
            edge.distance = value
        for conn in self.connections:
            same_pair = {conn.get("source"), conn.get("dest")} == {source, dest}
            if same_pair and (line is None or conn.get("line") == line):
                conn["distance"] = value
        return len(edges)

    # ------------------------------------------------------------- serialise
    def to_dict(self):
        """Return the current network as a dataset-style dictionary."""
        stations = [{"name": name, "lines": list(self.station_lines.get(name, []))}
                    for name in sorted(self.station_to_number)]
        connections = [dict(conn) for conn in self.connections]
        return {"stations": stations, "connections": connections}

    def save(self, path):
        """Write the current network to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
