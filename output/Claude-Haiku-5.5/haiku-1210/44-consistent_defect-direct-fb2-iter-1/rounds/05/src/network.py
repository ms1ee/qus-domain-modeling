"""Subway network model.

Responsibilities:
    * Build the station registry (name <-> number) and the weighted graph from
      the dataset. Each connection is usable in both directions (the reverse
      edge is added automatically unless the dataset already lists it).
    * Standardise user supplied station names (exact, normalised and nearest
      match).
    * Manage data: add new lines, modify station information and update
      inter-station distances.
    * Run data integrity checks (coverage, connection integrity, distance
      accuracy).
"""

import difflib
import re

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be represented in the network (PRD section 4.1).
MAIN_LINES = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

# Representative stations used for coverage checks.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan",),
    "Line 2": ("Xizhimen", "Dongzhimen"),
}

# Distance sanity limits (meters) used for accuracy warnings.
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 6000

# Similarity cut-off for accepting an unknown name as the nearest station.
FUZZY_MATCH_CUTOFF = 0.6


class StationNotFoundError(ValueError):
    """Raised when a station name does not correspond to any known station."""


def normalize_name(name):
    """Normalise a station name for comparison (ignores case, spaces, hyphens)."""
    return re.sub(r"[\s\-_']+", "", str(name)).casefold()


def _validate_distance(distance):
    """Validate a distance in meters and return it as an integer."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Distance must be a number of meters, got {distance!r}")
    if distance <= 0:
        raise ValueError("Distance must be a positive number of meters")
    return int(round(distance))


class DataIntegrityReport:
    """Result of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def is_ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self):
        """Return a human readable multi-line report."""
        lines = ["Data integrity check report"]
        lines.append(f"Errors: {len(self.errors)}")
        for item in self.errors:
            lines.append(f"  [ERROR] {item}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"  [WARN]  {item}")
        lines.append("Result: PASSED" if self.is_ok else "Result: FAILED")
        return "\n".join(lines)


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        graph: The weighted Graph (station numbers as vertices).
        station_to_number: Mapping station name -> station number.
        number_to_station: Mapping station number -> station name.
        line_stations: Mapping line name -> ordered list of station names.
    """

    def __init__(self, data=None, path=DATA_FILE_PATH):
        """Build the network from a dataset dict or from a JSON file."""
        if data is None:
            data = load_subway_data(path)
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self._normalized = {}  # normalised name -> canonical name
        self._next_number = 0
        self._build(data)

    # ------------------------------------------------------------ construction
    def _build(self, data):
        """Populate stations, lines and connections from the dataset."""
        for station in data.get("stations", []):
            name = str(station["name"]).strip()
            self._register_station(name)
            merged = self.graph.get_station_lines(name)
            merged += [str(line).strip() for line in station.get("lines", [])]
            self.graph.set_station_lines(name, merged)

        for conn in data.get("connections", []):
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            distance = int(conn["distance"])
            src_number = self._register_station(src)
            dst_number = self._register_station(dst)
            self._add_connection(src_number, dst_number, distance, line)
            self._index_line_station(line, src)
            self._index_line_station(line, dst)

    def _add_connection(self, a, b, distance, line):
        """Add a connection in both directions, skipping already existing edges."""
        if not self.graph.find_edges(a, b, line):
            self.graph.add_edge(Edge(a, b, distance, line))
        if not self.graph.find_edges(b, a, line):
            self.graph.add_edge(Edge(b, a, distance, line))

    def _register_station(self, name):
        """Return the number of a station, creating it if necessary."""
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self._normalized[normalize_name(name)] = name
        self.graph.add_vertex(number)
        return number

    def _index_line_station(self, line, name):
        """Record that a station is part of a line's station sequence."""
        stations = self.line_stations.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    # ----------------------------------------------------------------- queries
    def station_names(self):
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number of an exact station name.

        Raises:
            StationNotFoundError: If the station is unknown.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the lines a station belongs to."""
        return self.graph.get_station_lines(name)

    def line_names(self):
        """Return all known line names, sorted."""
        names = set(self.line_stations)
        for lines in self.graph.station_lines.values():
            names.update(lines)
        return sorted(names)

    def line_station_sequence(self, line):
        """Return the station names of a line in recorded order."""
        return list(self.line_stations.get(line, []))

    def transfer_stations(self):
        """Return {station name: lines} for stations served by several lines."""
        return {
            name: list(lines)
            for name, lines in self.graph.station_lines.items()
            if len(lines) > 1
        }

    def resolve_station(self, query):
        """Standardise a user supplied station name.

        Returns:
            tuple: (canonical name or None, exact_match flag). The canonical
            name is None when no station is close enough to the query.
        """
        text = "" if query is None else str(query).strip()
        if not text:
            return None, False
        if text in self.station_to_number:
            return text, True
        key = normalize_name(text)
        if key in self._normalized:
            return self._normalized[key], True
        matches = difflib.get_close_matches(
            key, list(self._normalized.keys()), n=1, cutoff=FUZZY_MATCH_CUTOFF
        )
        if matches:
            return self._normalized[matches[0]], False
        return None, False

    # ------------------------------------------------------------ data update
    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line (at least two).
            distances: Distances in meters between consecutive stations.
                Must contain len(station_names) - 1 positive values.
                Connections are created in both directions.

        Raises:
            ValueError: If the input is inconsistent.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.line_names():
            raise ValueError(f"Line '{line}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("Station names of a line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("Exactly one distance is required between consecutive stations")
        values = [_validate_distance(distance) for distance in distances]

        for name in names:
            self._register_station(name)
            lines = self.lines_of(name)
            if line not in lines:
                self.graph.set_station_lines(name, lines + [line])
            self._index_line_station(line, name)

        for index, distance in enumerate(values):
            a = self.station_to_number[names[index]]
            b = self.station_to_number[names[index + 1]]
            self._add_connection(a, b, distance, line)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Modify station information (rename and/or replace its lines).

        Args:
            old_name: Exact current station name.
            new_name: Optional new station name.
            lines: Optional new list of line names.

        Raises:
            StationNotFoundError: If old_name is unknown.
            ValueError: If the new name already exists or is empty.
        """
        if old_name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{old_name}' does not exist")
        number = self.station_to_number[old_name]
        target = old_name

        if new_name is not None:
            new = str(new_name).strip()
            if not new:
                raise ValueError("New station name must not be empty")
            if new != old_name:
                if new in self.station_to_number:
                    raise ValueError(f"Station '{new}' already exists")
                del self.station_to_number[old_name]
                self.station_to_number[new] = number
                self.number_to_station[number] = new
                self._normalized.pop(normalize_name(old_name), None)
                self._normalized[normalize_name(new)] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(old_name, [])
                for stations in self.line_stations.values():
                    stations[:] = [new if name == old_name else name for name in stations]
                target = new

        if lines is not None:
            self.graph.set_station_lines(target, [str(line) for line in lines])

    def update_distance(self, source_name, dest_name, distance, line=None, bidirectional=True):
        """Update the distance between two adjacent stations.

        Returns:
            int: Number of connections updated.

        Raises:
            StationNotFoundError: If a station is unknown.
            ValueError: If the distance is invalid or no connection exists.
        """
        source = self.number_of(source_name)
        dest = self.number_of(dest_name)
        value = _validate_distance(distance)
        count = self.graph.update_distance(source, dest, value, line)
        if bidirectional:
            count += self.graph.update_distance(dest, source, value, line)
        if count == 0:
            raise ValueError(f"No connection found between '{source_name}' and '{dest_name}'")
        return count

    # ------------------------------------------------------------ integrity
    def check_data(self):
        """Run data integrity checks and return a DataIntegrityReport."""
        report = DataIntegrityReport()
        known_lines = set(self.line_names())

        # 1. Coverage of main lines and representative stations.
        for line in MAIN_LINES:
            count = len(self.line_stations.get(line, []))
            if line not in known_lines:
                report.warnings.append(f"Coverage: main line '{line}' is not present in the network")
            elif count < 2:
                report.warnings.append(f"Coverage: main line '{line}' has fewer than two stations")
        for line, names in REPRESENTATIVE_STATIONS.items():
            for name in names:
                if name not in self.station_to_number:
                    report.warnings.append(
                        f"Coverage: representative station '{name}' of {line} is missing"
                    )
                elif line not in self.lines_of(name):
                    report.warnings.append(
                        f"Coverage: station '{name}' is not registered on {line}"
                    )

        # 2. Station and connection integrity.
        edges = list(self.graph.edges())
        incoming = {edge.dest for edge in edges}
        outgoing = {edge.source for edge in edges}
        for name in self.station_names():
            number = self.station_to_number[name]
            if name not in self.graph.station_lines:
                report.errors.append(f"Station '{name}' appears in connections but not in station data")
            elif not self.graph.station_lines[name]:
                report.errors.append(f"Station '{name}' has no line affiliation")
            if number not in incoming and number not in outgoing:
                report.warnings.append(f"Station '{name}' has no connections")

        seen = set()
        for edge in edges:
            src_name = self.name_of(edge.source)
            dst_name = self.name_of(edge.dest)
            key = (edge.source, edge.dest, edge.line)
            if key in seen:
                report.errors.append(
                    f"Duplicate connection {src_name} -> {dst_name} on {edge.line}"
                )
            seen.add(key)
            if edge.line not in self.graph.station_lines.get(src_name, []) or \
                    edge.line not in self.graph.station_lines.get(dst_name, []):
                report.warnings.append(
                    f"Connection {src_name} -> {dst_name} uses {edge.line}, "
                    f"which is not a line of both stations"
                )
            if not self.graph.find_edges(edge.dest, edge.source, edge.line):
                report.warnings.append(
                    f"Connection {src_name} -> {dst_name} on {edge.line} has no reverse connection"
                )

            # 3. Distance accuracy.
            if edge.distance <= 0:
                report.errors.append(
                    f"Non-positive distance {edge.distance} m for {src_name} -> {dst_name}"
                )
            elif not MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M:
                report.warnings.append(
                    f"Suspicious distance {edge.distance} m for {src_name} -> {dst_name} on {edge.line}"
                )

        return report
