"""Subway network management.

This module turns the raw dataset into a ``models.Graph`` with station
numbers, provides lookups (including standardised station-name matching),
supports data updates (adding lines, modifying station lines, updating
distances) and performs the data integrity checks.
"""

import unicodedata
from collections import deque

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from models import Edge, Graph

# Main lines that must be represented in the network.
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

# Plausible range of distances between adjacent stations (meters).
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


def normalize_name(name):
    """Normalise a station name for matching.

    Applies Unicode NFKC normalisation, removes all whitespace and folds
    case, so that e.g. ``"  line 1 "`` and ``"Line1"`` produce comparable keys.
    """
    text = unicodedata.normalize("NFKC", str(name))
    return "".join(text.split()).casefold()


class IntegrityReport:
    """Collected results of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def add_error(self, message):
        self.errors.append(message)

    def add_warning(self, message):
        self.warnings.append(message)

    def add_info(self, message):
        self.info.append(message)

    def format(self):
        """Return a human-readable text summary of the report."""
        out = ["Data integrity check", "=" * 60]
        out.extend(f"[INFO]    {item}" for item in self.info)
        out.extend(f"[WARNING] {item}" for item in self.warnings)
        out.extend(f"[ERROR]   {item}" for item in self.errors)
        out.append("-" * 60)
        if self.ok:
            out.append(f"Result: PASSED ({len(self.warnings)} warning(s))")
        else:
            out.append(
                f"Result: FAILED ({len(self.errors)} error(s), "
                f"{len(self.warnings)} warning(s))"
            )
        return "\n".join(out)


class SubwayNetwork:
    """Subway network model built from the dataset.

    Attributes:
        graph: ``models.Graph`` whose vertices are station numbers.
        station_to_number: dict mapping official station name -> station number.
        number_to_station: dict mapping station number -> official station name.
        line_stations: dict mapping line name -> list of station names on it.
        undeclared_stations: set of station names referenced by connections
            but missing from the station list.
    """

    def __init__(self, data=None):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self.undeclared_stations = set()
        self._normalized = {}
        if data is not None:
            self._build(data)

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network by loading the dataset from a JSON file."""
        return cls(load_subway_data(path))

    # ----- construction ------------------------------------------------------
    def _build(self, data):
        for entry in data["stations"]:
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                raise DataLoadError("station entries must have a non-empty name")
            self.add_station(name, entry.get("lines", []))

        for conn in data["connections"]:
            try:
                source = conn["source"]
                dest = conn["dest"]
                distance = conn["distance"]
                line = conn["line"]
            except KeyError as exc:
                raise DataLoadError(f"connection is missing field {exc}") from exc
            self._connect(source, dest, distance, line)

    def _connect(self, source_name, dest_name, distance, line):
        """Create an undirected connection, registering unknown stations."""
        for name in (source_name, dest_name):
            if name not in self.station_to_number:
                self.add_station(name)
                self.undeclared_stations.add(name)
        edge = Edge(
            self.station_to_number[source_name],
            self.station_to_number[dest_name],
            distance,
            line,
        )
        self.graph.add_edge(edge)
        return edge

    # ----- station management -----------------------------------------------
    def add_station(self, name, lines=()):
        """Add a station (or merge new lines into an existing station).

        Returns:
            int: The station number.
        """
        name = str(name).strip()
        if not name:
            raise ValueError("station name must not be empty")

        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self._normalized.setdefault(normalize_name(name), name)
            existing = []
        else:
            existing = self.graph.get_station_lines(name)

        merged = list(existing)
        for line in lines:
            if line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)

        for line in merged:
            members = self.line_stations.setdefault(line, [])
            if name not in members:
                members.append(name)
        return self.station_to_number[name]

    def has_station(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def find_station(self, raw_name):
        """Map a user-supplied name to the official station name.

        Matching ignores case, whitespace and Unicode compatibility differences.

        Returns:
            str or None: The official station name, or None if not found.
        """
        return self._normalized.get(normalize_name(raw_name))

    def get_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def get_number(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def lines_of(self, name):
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def transfer_stations(self):
        """Return the sorted list of transfer (multi-line) station names."""
        return sorted(name for name in self.station_to_number if self.is_transfer_station(name))

    def line_names(self):
        """Return all line names sorted alphabetically."""
        return sorted(self.line_stations)

    def stations_on_line(self, line):
        """Return the station names served by a line (empty if unknown)."""
        return list(self.line_stations.get(line, []))

    # ----- data updates ------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line through existing stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of existing station names on the line.
            distances: Distances in meters between consecutive stations
                (length ``len(station_names) - 1``).

        Raises:
            ValueError: If the input is invalid or the line already exists.
        """
        if not line_name or not str(line_name).strip():
            raise ValueError("line name must not be empty")
        if line_name in self.line_stations:
            raise ValueError(f"line {line_name!r} already exists")
        station_names = list(station_names)
        distances = list(distances)
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("expected one distance per pair of consecutive stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station list of a line must not contain duplicates")
        for name in station_names:
            if name not in self.station_to_number:
                raise ValueError(f"unknown station {name!r}; add it before adding the line")
        for distance in distances:
            _check_distance_value(distance)

        for name in station_names:
            self.add_station(name, [line_name])
        for index, distance in enumerate(distances):
            self._connect(station_names[index], station_names[index + 1], distance, line_name)

    def update_station_lines(self, name, lines):
        """Replace the list of lines serving an existing station."""
        if name not in self.station_to_number:
            raise ValueError(f"unknown station {name!r}")
        new_lines = []
        for line in lines:
            if line not in new_lines:
                new_lines.append(line)

        old_lines = self.graph.get_station_lines(name)
        for line in old_lines:
            if line not in new_lines and line in self.line_stations:
                members = self.line_stations[line]
                if name in members:
                    members.remove(name)
                if not members:
                    del self.line_stations[line]

        for line in new_lines:
            members = self.line_stations.setdefault(line, [])
            if name not in members:
                members.append(name)
        self.graph.set_station_lines(name, new_lines)

    def update_distance(self, source_name, dest_name, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            source_name: First station name.
            dest_name: Second station name.
            distance: New distance in meters (positive integer).
            line: Restrict the update to connections of this line, if given.

        Returns:
            int: Number of connections updated.

        Raises:
            ValueError: If the stations or connection are unknown, or the distance is invalid.
        """
        _check_distance_value(distance)
        for name in (source_name, dest_name):
            if name not in self.station_to_number:
                raise ValueError(f"unknown station {name!r}")
        a = self.station_to_number[source_name]
        b = self.station_to_number[dest_name]
        edges = [e for e in self.graph.edges_between(a, b) if line is None or e.line == line]
        if not edges:
            raise ValueError(f"no connection between {source_name!r} and {dest_name!r}")
        for edge in edges:
            edge.distance = distance
        return len(edges)

    # ----- integrity checking ------------------------------------------------
    def check_integrity(self, representative_stations=None):
        """Run the data integrity checks.

        Args:
            representative_stations: Optional dict mapping line name to a list of
                station names that must be present on that line.

        Returns:
            IntegrityReport: Errors, warnings and informational messages.
        """
        report = IntegrityReport()
        representative_stations = representative_stations or {}

        report.add_info(
            f"{len(self.station_to_number)} station(s), "
            f"{self.graph.num_edges} connection(s), {len(self.line_stations)} line(s)"
        )

        # 1. Station data coverage
        for line in MAIN_LINES:
            if not self.stations_on_line(line):
                report.add_error(f"main line '{line}' has no stations in the network")
        for line, names in representative_stations.items():
            for name in names:
                if name not in self.station_to_number:
                    report.add_error(f"representative station '{name}' of '{line}' is missing")
                elif line not in self.lines_of(name):
                    report.add_error(f"representative station '{name}' is not listed on '{line}'")

        for name in sorted(self.undeclared_stations):
            report.add_error(
                f"station '{name}' is referenced by a connection but not declared in stations"
            )
        for name in self.station_names():
            if not self.lines_of(name):
                report.add_warning(f"station '{name}' has no line information")

        # 2. Connection relationships
        seen_pairs = {}
        for edge in self.graph.edges():
            src = self.get_name(edge.source)
            dst = self.get_name(edge.dest)
            if edge.source == edge.dest:
                report.add_error(f"connection from '{src}' to itself on line '{edge.line}'")
                continue
            for name in (src, dst):
                if edge.line not in self.lines_of(name):
                    report.add_error(
                        f"connection '{src}' - '{dst}' is on line '{edge.line}', "
                        f"but station '{name}' does not list that line"
                    )
            key = (min(src, dst), max(src, dst), edge.line)
            seen_pairs[key] = seen_pairs.get(key, 0) + 1

            # 3. Distance accuracy
            distance = edge.distance
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                report.add_error(
                    f"connection '{src}' - '{dst}' has invalid distance {distance!r}"
                )
            elif not (MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M):
                report.add_warning(
                    f"connection '{src}' - '{dst}' has unusual distance {distance} m"
                )

        for (a, b, line), count in seen_pairs.items():
            if count > 1:
                report.add_warning(f"duplicate connection '{a}' - '{b}' on line '{line}'")

        # Transfer consistency: every claimed line should have a connection here.
        lines_at = {}
        for edge in self.graph.edges():
            lines_at.setdefault(edge.source, set()).add(edge.line)
            lines_at.setdefault(edge.dest, set()).add(edge.line)
        for name in self.station_names():
            number = self.station_to_number[name]
            for line in self.lines_of(name):
                if line not in lines_at.get(number, set()):
                    report.add_warning(
                        f"station '{name}' lists line '{line}' but has no connection on it"
                    )

        # 4. Connectivity
        vertices = self.graph.vertices()
        if not vertices:
            report.add_error("the network contains no stations")
        else:
            start = vertices[0]
            seen = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for edge in self.graph.adj(current):
                    nxt = edge.other(current)
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
            unreachable = [self.get_name(v) for v in vertices if v not in seen]
            if unreachable:
                report.add_error(
                    f"{len(unreachable)} station(s) unreachable from '{self.get_name(start)}': "
                    + ", ".join(unreachable[:10])
                    + (" ..." if len(unreachable) > 10 else "")
                )

        return report


def _check_distance_value(distance):
    """Validate that a distance is a positive integer number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, int):
        raise ValueError("distance must be an integer number of meters")
    if distance <= 0:
        raise ValueError("distance must be positive")
