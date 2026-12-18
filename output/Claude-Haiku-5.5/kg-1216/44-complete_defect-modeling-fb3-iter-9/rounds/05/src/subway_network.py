"""Subway network model: builds the weighted graph from the dataset and manages it.

Responsibilities:
    * building the Graph and the station/line indexes from the JSON dataset,
    * station and line name standardisation,
    * data update operations (adding lines, modifying stations, updating distances),
    * data integrity checks (main line coverage, connection and distance checks).
"""

import difflib
import math

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from errors import DataError, UnknownLineError, UnknownStationError
from models import Edge, Graph, Station

# Main lines that must be represented in the network (from the PRD).
REQUIRED_MAIN_LINES = (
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

# Distances outside this range (meters) are reported as suspicious.
MIN_PLAUSIBLE_DISTANCE_M = 100.0
MAX_PLAUSIBLE_DISTANCE_M = 8000.0


class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: list of problems that make the data unusable.
        warnings: list of suspicious but tolerable findings.
        info: list of informational messages.
    """

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def is_ok(self):
        """True when no errors were found."""
        return not self.errors

    def render_lines(self):
        """Return the report as a list of human-readable lines."""
        lines = []
        lines.extend(f"[INFO] {message}" for message in self.info)
        lines.extend(f"[WARN] {message}" for message in self.warnings)
        lines.extend(f"[ERROR] {message}" for message in self.errors)
        if self.is_ok:
            lines.append("Data integrity check passed.")
        else:
            lines.append(f"Data integrity check failed with {len(self.errors)} error(s).")
        return lines


def _normalize_name(name):
    """Normalise a station or line name for case/whitespace-insensitive matching."""
    return " ".join(name.split()).casefold()


def _require_str(record, key, context):
    """Return a required non-empty string field from a dataset record."""
    value = record.get(key) if isinstance(record, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise DataError(f"{context}: field '{key}' must be a non-empty string")
    return value.strip()


def _require_str_list(record, key, context):
    """Return an optional list-of-strings field from a dataset record."""
    value = record.get(key, []) if isinstance(record, dict) else []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise DataError(f"{context}: field '{key}' must be a list of strings")
    return [item.strip() for item in value if item.strip()]


def _validate_distance(value, context):
    """Return ``value`` as a positive float number of meters or raise DataError."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataError(f"{context}: distance must be a number of meters")
    if not math.isfinite(value) or value <= 0:
        raise DataError(f"{context}: distance must be a positive finite number")
    return float(value)


class SubwayNetwork:
    """Weighted graph model of the Beijing Subway network with name indexes.

    Attributes:
        graph: the Graph instance holding adjacency lists and station lines.
        stations: dict mapping station number -> Station.
        lines: dict mapping line name -> list of station names on that line.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
        self.graph = Graph()
        self.stations = {}
        self.lines = {}
        self._name_index = {}
        self._declared_lines = {}
        self._build_warnings = []
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _add_station(self, name):
        """Create a new station with the next free number and return that number."""
        number = len(self.stations) + 1
        self.stations[number] = Station(id=number, name=name, number=f"{number:04d}")
        self._name_index[name] = number
        self._declared_lines[name] = []
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, [])
        return number

    def _register_membership(self, line, station_name):
        """Record that ``station_name`` is served by ``line``."""
        members = self.lines.setdefault(line, [])
        if station_name not in members:
            members.append(station_name)

    def _attach_line(self, station_name, line):
        """Ensure a station's line list contains ``line``, warning if it was undeclared."""
        lines = self.graph.station_lines.setdefault(station_name, [])
        if line not in lines:
            if station_name in self._declared_lines and self._declared_lines[station_name] is not None:
                self._build_warnings.append(
                    f"connection on line '{line}' at '{station_name}' is not declared in station lines"
                )
            lines.append(line)
        self._register_membership(line, station_name)

    def _build(self, data):
        """Populate the graph and indexes from the dataset dictionary."""
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise DataError("'stations' and 'connections' must both be lists")

        for index, record in enumerate(stations):
            context = f"stations[{index}]"
            name = _require_str(record, "name", context)
            if name in self._name_index:
                raise DataError(f"duplicate station name '{name}'")
            declared = _require_str_list(record, "lines", context)
            self._add_station(name)
            self._declared_lines[name] = list(declared)
            self.graph.set_station_lines(name, declared)
            for line in declared:
                self._register_membership(line, name)

        for index, record in enumerate(connections):
            context = f"connections[{index}]"
            source = _require_str(record, "source", context)
            dest = _require_str(record, "dest", context)
            line = _require_str(record, "line", context)
            distance = _validate_distance(record.get("distance"), context)
            if source == dest:
                raise DataError(f"{context}: a connection cannot join a station to itself")
            for name in (source, dest):
                if name not in self._name_index:
                    self._add_station(name)
                    self._build_warnings.append(
                        f"station '{name}' appears in connections but not in the station list"
                    )
            self._attach_line(source, line)
            self._attach_line(dest, line)
            self.graph.add_edge(
                Edge(self._name_index[source], self._name_index[dest], distance, line)
            )

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def standardize_station_name(self, name):
        """Return the official station name matching ``name``.

        Matching ignores surrounding whitespace, repeated inner whitespace and case.

        Raises:
            UnknownStationError: if no station matches; includes close suggestions.
        """
        if not isinstance(name, str):
            raise UnknownStationError(str(name))
        stripped = name.strip()
        if stripped in self._name_index:
            return stripped
        key = _normalize_name(stripped)
        for official in self._name_index:
            if _normalize_name(official) == key:
                return official
        suggestions = difflib.get_close_matches(stripped, list(self._name_index), n=3, cutoff=0.6)
        raise UnknownStationError(stripped, suggestions)

    def get_station_number(self, name):
        """Return the graph station number of the station called ``name``."""
        return self._name_index[self.standardize_station_name(name)]

    def get_station_name(self, number):
        """Return the official name of the station with graph number ``number``."""
        return self.stations[number].name

    def get_station_lines(self, name):
        """Return a copy of the lines serving the station ``name``."""
        official = self.standardize_station_name(name)
        return self.graph.get_station_lines(official)

    def get_line_names(self):
        """Return the list of known line names in insertion order."""
        return list(self.lines.keys())

    def resolve_line_name(self, name):
        """Return the canonical line name matching ``name`` (case-insensitive).

        Raises:
            UnknownLineError: if no line matches.
        """
        if not isinstance(name, str):
            raise UnknownLineError(str(name))
        stripped = name.strip()
        if stripped in self.lines:
            return stripped
        key = _normalize_name(stripped)
        for official in self.lines:
            if _normalize_name(official) == key:
                return official
        suggestions = difflib.get_close_matches(stripped, list(self.lines), n=3, cutoff=0.6)
        raise UnknownLineError(stripped, suggestions)

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def _ensure_station(self, name):
        """Return the number of station ``name``, creating it if necessary."""
        cleaned = name.strip()
        if not cleaned:
            raise DataError("station name must not be empty")
        if cleaned in self._name_index:
            return self._name_index[cleaned]
        return self._add_station(cleaned)

    def add_line(self, line_name, segments):
        """Add a new line made of ``segments``.

        Args:
            line_name: name of the new line; must not already exist.
            segments: iterable of ``(station_name, station_name, distance_m)``
                tuples describing adjacent station pairs. Unknown stations are created.

        Raises:
            DataError: on duplicate line names, empty segments or invalid distances.
        """
        cleaned = (line_name or "").strip()
        if not cleaned:
            raise DataError("line name must not be empty")
        if cleaned in self.lines:
            raise DataError(f"line '{cleaned}' already exists")
        segments = list(segments)
        if not segments:
            raise DataError("a new line requires at least one segment")
        for index, (source, dest, distance) in enumerate(segments):
            context = f"segments[{index}]"
            distance = _validate_distance(distance, context)
            a = self._ensure_station(source)
            b = self._ensure_station(dest)
            if a == b:
                raise DataError(f"{context}: a connection cannot join a station to itself")
            self._attach_line(self.stations[a].name, cleaned)
            self._attach_line(self.stations[b].name, cleaned)
            self.graph.add_edge(Edge(a, b, distance, cleaned))
        return cleaned

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace the lines serving it.

        Args:
            name: current station name (standardised before lookup).
            new_name: optional new official name.
            lines: optional new list of line names.

        Raises:
            DataError: on name clashes or when removing a line still in use.
        """
        current = self.standardize_station_name(name)
        number = self._name_index[current]
        station = self.stations[number]

        if new_name is not None and new_name.strip() and new_name.strip() != current:
            target = new_name.strip()
            if target in self._name_index:
                raise DataError(f"station '{target}' already exists")
            del self._name_index[current]
            self._name_index[target] = number
            station.name = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(current, [])
            self._declared_lines[target] = self._declared_lines.pop(current, [])
            for members in self.lines.values():
                for index, member in enumerate(members):
                    if member == current:
                        members[index] = target
            current = target

        if lines is not None:
            cleaned = []
            for line in lines:
                text = (line or "").strip()
                if text and text not in cleaned:
                    cleaned.append(text)
            old_lines = self.graph.get_station_lines(current)
            for removed in (line for line in old_lines if line not in cleaned):
                if any(edge.line == removed for edge in self.graph.adjacent(number)):
                    raise DataError(
                        f"station '{current}' still has connections on line '{removed}'"
                    )
                members = self.lines.get(removed, [])
                if current in members:
                    members.remove(current)
            self.graph.set_station_lines(current, cleaned)
            for line in cleaned:
                self._register_membership(line, current)
        return station

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connections between two stations.

        Args:
            source: first station name.
            dest: second station name.
            distance: new distance in meters (positive number).
            line: optional line name restricting which connection is updated.

        Returns:
            The number of connections updated.

        Raises:
            DataError: if the distance is invalid or no connection exists.
        """
        new_distance = _validate_distance(distance, "update_distance")
        a = self.get_station_number(source)
        b = self.get_station_number(dest)
        target_line = self.resolve_line_name(line) if line else None
        count = 0
        for edge in self.graph.adjacent(a):
            if edge.other(a) != b:
                continue
            if target_line is not None and edge.line != target_line:
                continue
            edge.distance = new_distance
            count += 1
        if count == 0:
            raise DataError(f"no connection between '{source}' and '{dest}'")
        return count

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return the network as a dataset dictionary compatible with the JSON format."""
        stations = []
        for number in sorted(self.stations):
            name = self.stations[number].name
            stations.append({"name": name, "lines": self.graph.get_station_lines(name)})
        connections = []
        for edge in self.graph.edges():
            connections.append(
                {
                    "source": self.stations[edge.source].name,
                    "dest": self.stations[edge.dest].name,
                    "distance": int(round(edge.distance)),
                    "line": edge.line,
                }
            )
        return {"stations": stations, "connections": connections}

    def save(self, path):
        """Save the current network to a JSON file at ``path``."""
        save_subway_data(self.to_dict(), path)

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def _connected_component_sizes(self):
        """Return a list with the number of stations in each connected component."""
        seen = set()
        sizes = []
        for start in self.stations:
            if start in seen:
                continue
            seen.add(start)
            stack = [start]
            size = 0
            while stack:
                node = stack.pop()
                size += 1
                for edge in self.graph.adjacent(node):
                    other = edge.other(node)
                    if other not in seen:
                        seen.add(other)
                        stack.append(other)
            sizes.append(size)
        return sizes

    def check_integrity(self):
        """Run the data integrity checks and return an IntegrityReport.

        Checks performed:
            * coverage of the required main lines,
            * every station has at least one line and at least one connection,
            * connection lines are served by both endpoint stations,
            * distances are positive and plausible,
            * duplicate connections and graph connectivity.
        """
        report = IntegrityReport()
        report.warnings.extend(self._build_warnings)

        for line in REQUIRED_MAIN_LINES:
            members = self.lines.get(line, [])
            if not members:
                report.errors.append(f"main line '{line}' is missing from the network")
            elif len(members) < 2:
                report.errors.append(f"main line '{line}' has fewer than 2 stations")
            else:
                report.info.append(f"main line '{line}' covers {len(members)} stations")

        for number, station in self.stations.items():
            if not self.graph.get_station_lines(station.name):
                report.errors.append(f"station '{station.name}' is not assigned to any line")
            if not self.graph.adjacent(number):
                report.errors.append(f"station '{station.name}' has no connections")

        seen_pairs = set()
        for edge in self.graph.edges():
            source_name = self.stations[edge.source].name
            dest_name = self.stations[edge.dest].name
            label = f"connection '{source_name}' - '{dest_name}' ({edge.line})"
            if edge.distance <= 0:
                report.errors.append(f"{label} has non-positive distance {edge.distance}")
            elif not MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M:
                report.warnings.append(
                    f"{label} has implausible distance {edge.distance:.0f} m"
                )
            for name in (source_name, dest_name):
                if edge.line not in self.graph.get_station_lines(name):
                    report.errors.append(f"{label}: station '{name}' is not served by this line")
            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            if key in seen_pairs:
                report.warnings.append(f"duplicate {label}")
            seen_pairs.add(key)

        sizes = self._connected_component_sizes()
        if len(sizes) > 1:
            report.warnings.append(
                f"network has {len(sizes)} disconnected components (sizes {sizes})"
            )
        report.info.append(
            f"{len(self.stations)} stations, {len(self.graph.edges())} connections, "
            f"{len(self.lines)} lines"
        )
        return report
