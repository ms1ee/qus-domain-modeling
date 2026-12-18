"""Subway network modeling: stations, lines, connections and data management.

This module builds the weighted undirected graph from the dataset, maintains
the station-name to station-number mapping, provides data update operations
(adding lines, modifying stations, updating distances) and integrity checks.
"""

import re
import unicodedata
from collections import deque

from models import Edge, Graph

# Main lines that must be represented in the network (PRD section 4.1).
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Distances above this value (meters) are reported as suspicious warnings.
MAX_REASONABLE_DISTANCE_M = 15000

_NAME_SUFFIXES = ("站", "station")


class SubwayDataError(ValueError):
    """Raised when the dataset structure cannot be interpreted."""


def normalize_name(name):
    """Normalize a station or line name.

    Applies Unicode NFKC normalization, strips surrounding whitespace and
    collapses internal whitespace runs into a single space.

    Args:
        name: Raw name (any type; non-strings yield an empty string).

    Returns:
        str: The standardized name, possibly empty.
    """
    if not isinstance(name, str):
        return ""
    text = unicodedata.normalize("NFKC", name)
    return re.sub(r"\s+", " ", text).strip()


def _lookup_key(name):
    """Build a case-insensitive lookup key that ignores spaces and station suffixes."""
    key = normalize_name(name).casefold()
    for suffix in _NAME_SUFFIXES:
        if key.endswith(suffix) and len(key) > len(suffix):
            key = key[: -len(suffix)]
            break
    return key.replace(" ", "")


def _validate_distance(distance):
    """Validate a distance in meters and return it as int when integral.

    Raises:
        ValueError: If the value is not a positive finite number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"distance must be a number, got {distance!r}")
    value = float(distance)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError("distance must be finite")
    if value <= 0:
        raise ValueError(f"distance must be positive, got {distance!r}")
    return int(value) if value.is_integer() else value


def _dedupe(items):
    """Return a list with duplicates removed, preserving order."""
    return list(dict.fromkeys(items))


class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: List of error messages (data is invalid).
        warnings: List of warning messages (data is suspicious).
        info: List of informational messages.
    """

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True when no errors were found."""
        return not self.errors

    def format(self):
        """Return a human-readable text representation of the report."""
        lines = ["Data integrity check"]
        for message in self.info:
            lines.append(f"  [INFO] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN] {message}")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        if self.ok:
            lines.append(f"Result: PASSED ({len(self.warnings)} warning(s))")
        else:
            lines.append(f"Result: FAILED ({len(self.errors)} error(s), {len(self.warnings)} warning(s))")
        return "\n".join(lines)


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        graph: The ``Graph`` instance holding adjacency lists.
        station_to_number: Mapping of official station name to station number.
        number_to_station: List mapping station number to official name.
        station_lines: Alias of ``graph.station_lines`` (name -> lines).
        connections: List of connection records (dicts with source, dest,
            distance, line) mirroring the dataset.
        load_issues: Messages describing records skipped while loading.
    """

    def __init__(self, data=None):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = []
        self.station_lines = self.graph.station_lines
        self.connections = []
        self.load_issues = []
        self._lookup = {}
        self._auto_added = []
        if data is not None:
            self.load(data)

    # ----- loading ---------------------------------------------------------

    def load(self, data):
        """Populate the network from a dataset dict.

        Invalid records are skipped and recorded in ``load_issues`` so that
        the integrity check can report them instead of aborting.

        Raises:
            SubwayDataError: If ``data`` is not a dict.
        """
        if not isinstance(data, dict):
            raise SubwayDataError("subway data must be a dict")
        for item in data.get("stations", []):
            try:
                if not isinstance(item, dict):
                    raise ValueError("station record must be an object")
                self.add_station(item.get("name"), item.get("lines", []))
            except (ValueError, TypeError) as exc:
                self.load_issues.append(f"Invalid station record {item!r}: {exc}")
        for conn in data.get("connections", []):
            try:
                if not isinstance(conn, dict):
                    raise ValueError("connection record must be an object")
                src = conn.get("source")
                dst = conn.get("dest")
                line = normalize_name(conn.get("line"))
                for name in (src, dst):
                    if normalize_name(name) and not self.has_station(name):
                        self.add_station(name, [line])
                        self._auto_added.append(normalize_name(name))
                self.add_connection(src, dst, conn.get("distance"), line)
            except (ValueError, TypeError, KeyError) as exc:
                self.load_issues.append(f"Invalid connection record {conn!r}: {exc}")

    def to_dict(self):
        """Export the network in the same structure as the dataset file."""
        stations = [
            {"name": name, "lines": list(self.station_lines.get(name, []))}
            for name in self.number_to_station
        ]
        connections = [dict(conn) for conn in self.connections]
        return {"stations": stations, "connections": connections}

    # ----- lookups ---------------------------------------------------------

    def resolve_station(self, name):
        """Return the official station name for ``name`` or None if unknown.

        Matching is case-insensitive and ignores spaces and the station suffix.
        """
        key = _lookup_key(name)
        if not key:
            return None
        return self._lookup.get(key)

    def has_station(self, name):
        """Return True if ``name`` resolves to a known station."""
        return self.resolve_station(name) is not None

    def _require(self, name):
        official = self.resolve_station(name)
        if official is None:
            raise KeyError(f"Station '{name}' does not exist")
        return official

    def get_station_number(self, name):
        """Return the station number for a station name.

        Raises:
            KeyError: If the station does not exist.
        """
        return self.station_to_number[self._require(name)]

    def get_station_name(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def get_lines(self, name):
        """Return a copy of the list of lines serving a station."""
        return list(self.station_lines[self._require(name)])

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.get_lines(name)) > 1

    def transfer_stations(self):
        """Return a sorted list of station names served by multiple lines."""
        return sorted(name for name, lines in self.station_lines.items() if len(lines) > 1)

    def station_names(self):
        """Return a sorted list of all official station names."""
        return sorted(self.station_to_number.keys())

    def all_lines(self):
        """Return a sorted list of all line names appearing in the network."""
        lines = set()
        for station_line_list in self.station_lines.values():
            lines.update(station_line_list)
        for conn in self.connections:
            lines.add(conn["line"])
        return sorted(lines)

    def resolve_line(self, line_name):
        """Return the official line name matching ``line_name`` (case-insensitive) or None."""
        key = normalize_name(line_name).casefold()
        if not key:
            return None
        for line in self.all_lines():
            if line.casefold() == key:
                return line
        return None

    # ----- construction ----------------------------------------------------

    def add_station(self, name, lines=None):
        """Add a station, or merge lines into an existing station.

        Args:
            name: Station name.
            lines: Iterable of line names serving the station.

        Returns:
            int: The station number.

        Raises:
            ValueError: If the name is empty.
        """
        name_std = normalize_name(name)
        if not name_std:
            raise ValueError("station name must be a non-empty string")
        if isinstance(lines, str):
            lines = [lines]
        new_lines = [normalize_name(l) for l in (lines or [])]
        new_lines = [l for l in new_lines if l]

        official = self.resolve_station(name_std)
        if official is not None:
            merged = self.station_lines[official]
            for line in new_lines:
                if line not in merged:
                    merged.append(line)
            return self.station_to_number[official]

        number = len(self.number_to_station)
        self.number_to_station.append(name_std)
        self.station_to_number[name_std] = number
        self._lookup[_lookup_key(name_std)] = name_std
        self.graph.add_node(number)
        self.graph.set_station_lines(name_std, _dedupe(new_lines))
        return number

    def add_connection(self, source, dest, distance, line):
        """Add a direct connection between two existing stations.

        Args:
            source: Name of the first station.
            dest: Name of the second station.
            distance: Distance in meters (positive number).
            line: Line name operating the connection.

        Raises:
            KeyError: If a station does not exist.
            ValueError: For invalid distance, empty line, or self-loops.
        """
        a = self._require(source)
        b = self._require(dest)
        if a == b:
            raise ValueError(f"connection from '{a}' to itself is not allowed")
        line_std = normalize_name(line)
        if not line_std:
            raise ValueError("line name must be a non-empty string")
        dist = _validate_distance(distance)
        self.graph.add_edge(Edge(self.station_to_number[a], self.station_to_number[b], dist, line_std))
        self.connections.append({"source": a, "dest": b, "distance": dist, "line": line_std})

    # ----- data update -----------------------------------------------------

    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names (at least 2).
            distances: List of distances in meters between consecutive stations.

        Returns:
            int: Number of connections added.

        Raises:
            ValueError: If the line exists, the sequence is malformed, or a
                distance is invalid.
        """
        line_std = normalize_name(line_name)
        if not line_std:
            raise ValueError("line name must be a non-empty string")
        if self.resolve_line(line_std) is not None:
            raise ValueError(f"line '{line_std}' already exists")
        names = [normalize_name(n) for n in station_names]
        if len(names) < 2 or any(not n for n in names):
            raise ValueError("a new line needs at least two non-empty station names")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        for i in range(len(names) - 1):
            if names[i] == names[i + 1]:
                raise ValueError("consecutive stations must be different")
        for distance in distances:
            _validate_distance(distance)
        for name in names:
            self.add_station(name, [line_std])
        for i, distance in enumerate(distances):
            self.add_connection(names[i], names[i + 1], distance, line_std)
        return len(distances)

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or lines.

        Args:
            name: Current station name.
            new_name: Optional new official name.
            lines: Optional replacement list of lines.

        Returns:
            str: The (possibly new) official station name.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is empty or already used.
        """
        official = self._require(name)
        if lines is not None:
            if isinstance(lines, str):
                lines = [lines]
            cleaned = [normalize_name(l) for l in lines]
            self.station_lines[official] = _dedupe([l for l in cleaned if l])
        if new_name is None:
            return official
        new_std = normalize_name(new_name)
        if not new_std:
            raise ValueError("new station name must be non-empty")
        if new_std == official:
            return official
        existing = self.resolve_station(new_std)
        if existing is not None and existing != official:
            raise ValueError(f"station '{existing}' already exists")
        number = self.station_to_number.pop(official)
        self._lookup.pop(_lookup_key(official), None)
        self.station_to_number[new_std] = number
        self.number_to_station[number] = new_std
        self._lookup[_lookup_key(new_std)] = new_std
        self.station_lines[new_std] = self.station_lines.pop(official)
        for conn in self.connections:
            if conn["source"] == official:
                conn["source"] = new_std
            if conn["dest"] == official:
                conn["dest"] = new_std
        return new_std

    def update_distance(self, a, b, distance, line=None):
        """Update the distance between two directly connected stations.

        Args:
            a: First station name.
            b: Second station name.
            distance: New distance in meters.
            line: Optional line name to restrict the update.

        Returns:
            int: Number of connections updated.

        Raises:
            KeyError: If a station does not exist.
            ValueError: If the distance is invalid or no connection exists.
        """
        na = self._require(a)
        nb = self._require(b)
        dist = _validate_distance(distance)
        line_std = normalize_name(line) if line else None
        count = self.graph.update_edge_distance(
            self.station_to_number[na], self.station_to_number[nb], dist, line_std
        )
        if count == 0:
            raise ValueError(f"no connection exists between '{na}' and '{nb}'")
        for conn in self.connections:
            if {conn["source"], conn["dest"]} == {na, nb} and (line_std is None or conn["line"] == line_std):
                conn["distance"] = dist
        return count

    # ----- integrity -------------------------------------------------------

    def check_integrity(self):
        """Run data integrity checks.

        Checks performed:
            * Coverage of main lines (each main line must have stations).
            * Station data (stations without lines, isolated stations).
            * Connection integrity (valid endpoints, bidirectional consistency,
              conflicting duplicate distances, line membership of endpoints).
            * Distance accuracy (suspiciously large distances).
            * Graph connectivity.

        Returns:
            IntegrityReport: The collected errors, warnings and information.
        """
        report = IntegrityReport()

        # Coverage of main lines.
        for line in MAIN_LINES:
            stations_on_line = {n for n, lines in self.station_lines.items() if line in lines}
            for conn in self.connections:
                if conn["line"] == line:
                    stations_on_line.add(conn["source"])
                    stations_on_line.add(conn["dest"])
            if not stations_on_line:
                report.errors.append(f"Main line '{line}' has no stations in the network")
            elif len(stations_on_line) < 2:
                report.warnings.append(f"Main line '{line}' has only {len(stations_on_line)} station")

        # Load-time problems.
        for issue in self.load_issues:
            report.errors.append(issue)
        for name in _dedupe(self._auto_added):
            report.warnings.append(
                f"Station '{name}' is referenced by a connection but missing from the station list"
            )

        # Station data.
        connected_numbers = set()
        for conn in self.connections:
            connected_numbers.add(self.station_to_number[conn["source"]])
            connected_numbers.add(self.station_to_number[conn["dest"]])
        for name in self.number_to_station:
            if not self.station_lines.get(name):
                report.warnings.append(f"Station '{name}' has no line information")
            if self.station_to_number[name] not in connected_numbers:
                report.warnings.append(f"Station '{name}' has no connections")

        # Connection integrity and distance accuracy.
        seen = {}
        for conn in self.connections:
            a, b, dist, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
            if a == b:
                report.errors.append(f"Connection from '{a}' to itself on {line}")
                continue
            if dist > MAX_REASONABLE_DISTANCE_M:
                report.warnings.append(
                    f"Distance {dist} m between '{a}' and '{b}' ({line}) is unusually large"
                )
            for endpoint in (a, b):
                if line not in self.station_lines.get(endpoint, []):
                    report.warnings.append(
                        f"Station '{endpoint}' is connected on {line} but is not listed as serving it"
                    )
            key = (frozenset((a, b)), line)
            if key in seen and seen[key] != dist:
                report.errors.append(
                    f"Conflicting distances between '{a}' and '{b}' on {line}: {seen[key]} m vs {dist} m"
                )
            seen.setdefault(key, dist)

        # Connectivity.
        components = self._component_sizes()
        if len(components) > 1:
            report.warnings.append(
                f"Network has {len(components)} disconnected components (sizes: {components})"
            )

        report.info.append(
            f"Stations: {len(self.number_to_station)}, connections: {len(self.connections)}, "
            f"lines: {len(self.all_lines())}"
        )
        return report

    def _component_sizes(self):
        """Return the sizes of connected components, largest first."""
        visited = set()
        sizes = []
        for start in self.graph.nodes():
            if start in visited:
                continue
            queue = deque([start])
            visited.add(start)
            count = 0
            while queue:
                node = queue.popleft()
                count += 1
                for edge in self.graph.adjacent(node):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            sizes.append(count)
        return sorted(sizes, reverse=True)
