"""Subway network management: station registry, graph construction,
data updates and data integrity checks."""

import difflib

from errors import NetworkError, StationNotFoundError
from models import Edge, Graph

# Main lines that must be covered by the dataset for the integrity check.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances (meters) outside this range are reported as suspicious.
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 8000


def _normalize(name):
    """Normalize a station name for lenient matching (case, spaces, trailing '站')."""
    text = "".join(name.split()).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


def _positive_int(value, what):
    """Validate and return a strictly positive integer."""
    if isinstance(value, bool):
        raise NetworkError(f"{what} must be a positive integer")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise NetworkError(f"{what} must be a positive integer") from exc
    if number <= 0 or number != value:
        raise NetworkError(f"{what} must be a positive integer")
    return number


class IntegrityReport:
    """Result of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    def add_error(self, message):
        self.errors.append(message)

    def add_warning(self, message):
        self.warnings.append(message)

    @property
    def is_ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def to_text(self):
        """Render the report as human-readable text."""
        lines = ["Data integrity check: " + ("PASSED" if self.is_ok else "FAILED")]
        lines.append(f"Errors: {len(self.errors)}, warnings: {len(self.warnings)}")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN]  {message}")
        return "\n".join(lines)


class SubwayNetwork:
    """Holds the subway graph together with the station name <-> number mapping."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise NetworkError("subway data must be a dictionary")
        self.graph = Graph()
        self.station_to_number = {}       # official name -> station number
        self._number_to_name = []         # station number -> official name
        self._normalized = {}             # normalized name -> official name
        self._build_errors = []
        self._unlisted_refs = set()       # connection endpoints missing from stations
        self._build(data)

    # ----- construction -----

    def _build(self, data):
        stations = data.get("stations", [])
        connections = data.get("connections", [])
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise NetworkError("'stations' and 'connections' must be lists")

        for index, entry in enumerate(stations):
            try:
                name = str(entry["name"]).strip()
                lines = [str(line).strip() for line in entry.get("lines", [])]
            except (KeyError, TypeError, AttributeError):
                self._build_errors.append(f"station entry #{index} is malformed")
                continue
            if not name:
                self._build_errors.append(f"station entry #{index} has an empty name")
                continue
            self._ensure_station(name, lines)

        known_names = set(self.station_to_number)
        for index, conn in enumerate(connections):
            try:
                source = str(conn["source"]).strip()
                dest = str(conn["dest"]).strip()
                distance = int(conn["distance"])
                line = str(conn["line"]).strip()
            except (KeyError, TypeError, ValueError):
                self._build_errors.append(f"connection entry #{index} is malformed")
                continue
            if source == dest:
                self._build_errors.append(f"connection entry #{index} links a station to itself")
                continue
            for name in (source, dest):
                if name not in known_names:
                    self._unlisted_refs.add(name)
            src_num = self._ensure_station(source)
            dst_num = self._ensure_station(dest)
            self.graph.add_edge(Edge(src_num, dst_num, distance, line))

    def _ensure_station(self, name, lines=None):
        """Return the number of a station, creating it if necessary."""
        if name not in self.station_to_number:
            number = len(self._number_to_name)
            self._number_to_name.append(name)
            self.station_to_number[name] = number
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
            self._normalized.setdefault(_normalize(name), name)
        number = self.station_to_number[name]
        if lines:
            current = self.graph.station_lines[name]
            for line in lines:
                if line not in current:
                    current.append(line)
        return number

    # ----- lookup -----

    def name_of(self, number):
        """Return the official station name of a station number."""
        return self._number_to_name[number]

    def resolve(self, name):
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"station '{name}' does not exist")
        return self.station_to_number[name]

    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def station_count(self):
        """Return the number of stations."""
        return len(self._number_to_name)

    def line_names(self):
        """Return all known line names, sorted."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for edge in self.graph.edges():
            names.add(edge.line)
        return sorted(names)

    def stations_on_line(self, line):
        """Return the names of stations serving a line, sorted."""
        return sorted(name for name, lines in self.graph.station_lines.items()
                      if line in lines)

    def station_lines_of(self, name):
        """Return the lines serving an official station name."""
        return self.graph.get_station_lines(name)

    def standardize_station(self, raw_name, role="Starting"):
        """Map user input to the official station name.

        Matching ignores case, whitespace and a trailing '站'. Unknown names
        raise StationNotFoundError with close suggestions when available.

        Args:
            raw_name: Name typed by the user.
            role: "Starting" or "Ending", used in the error message.

        Returns:
            str: The official station name.
        """
        name = (raw_name or "").strip()
        if name in self.station_to_number:
            return name
        official = self._normalized.get(_normalize(name))
        if official is not None:
            return official
        message = f"{role} station '{name}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(name, list(self.station_to_number), n=3, cutoff=0.6)
        if suggestions:
            message += ". Did you mean: " + ", ".join(suggestions) + "?"
        raise StationNotFoundError(message)

    # ----- data update mechanisms -----

    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and segment distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            NetworkError: If the input is invalid or the line already exists.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise NetworkError("line name must not be empty")
        if line_name in self.line_names():
            raise NetworkError(f"line '{line_name}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise NetworkError("a new line needs at least two stations")
        if any(not name for name in names):
            raise NetworkError("station names must not be empty")
        if len(set(names)) != len(names):
            raise NetworkError("a line must not contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise NetworkError("one distance is required for each pair of consecutive stations")
        checked = [_positive_int(d, "distance") for d in distances]

        numbers = [self._ensure_station(name) for name in names]
        for index, distance in enumerate(checked):
            self.graph.add_edge(Edge(numbers[index], numbers[index + 1], distance, line_name))
        for name in names:
            lines = self.graph.station_lines[name]
            if line_name not in lines:
                lines.append(line_name)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            str: The official name of the station after modification.
        """
        if old_name not in self.station_to_number:
            raise StationNotFoundError(f"station '{old_name}' does not exist")
        number = self.station_to_number[old_name]
        current = old_name

        if new_name is not None and new_name.strip() and new_name.strip() != old_name:
            target = new_name.strip()
            if target in self.station_to_number:
                raise NetworkError(f"station '{target}' already exists")
            del self.station_to_number[old_name]
            self.station_to_number[target] = number
            self._number_to_name[number] = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(old_name)
            if self._normalized.get(_normalize(old_name)) == old_name:
                del self._normalized[_normalize(old_name)]
            self._normalized.setdefault(_normalize(target), target)
            current = target

        if lines is not None:
            unique = []
            for line in lines:
                text = str(line).strip()
                if text and text not in unique:
                    unique.append(text)
            self.graph.station_lines[current] = unique
        return current

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            station_a, station_b: Official station names.
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict the update.

        Returns:
            int: Number of connections updated.
        """
        if station_a not in self.station_to_number:
            raise StationNotFoundError(f"station '{station_a}' does not exist")
        if station_b not in self.station_to_number:
            raise StationNotFoundError(f"station '{station_b}' does not exist")
        value = _positive_int(distance, "distance")
        num_a = self.station_to_number[station_a]
        num_b = self.station_to_number[station_b]
        matches = [edge for edge in self.graph.adj(num_a)
                   if edge.other_end(num_a) == num_b and (line is None or edge.line == line)]
        if not matches:
            raise NetworkError(f"no connection between '{station_a}' and '{station_b}'")
        for edge in matches:
            edge.distance = value
        return len(matches)

    # ----- data integrity -----

    def check_integrity(self):
        """Run the data integrity checks.

        Checks performed:
          * coverage: main lines are present, stations have line information
          * connections: endpoints are known stations, no duplicates, lines
            match the station line lists, network is connected
          * distances: positive, and within a reasonable operational range

        Returns:
            IntegrityReport
        """
        report = IntegrityReport()
        for message in self._build_errors:
            report.add_error(message)

        if self.station_count() == 0:
            report.add_error("no stations are defined")

        # Station data coverage.
        covered_lines = {edge.line for edge in self.graph.edges()}
        for line in REQUIRED_LINES:
            if line not in covered_lines:
                report.add_error(f"main line '{line}' is not covered by any connection")
        for name in self.station_names():
            if not self.graph.get_station_lines(name):
                report.add_warning(f"station '{name}' has no line information")

        # Connection relationships.
        for name in sorted(self._unlisted_refs):
            report.add_error(f"connection references station '{name}' missing from the station list")

        seen = set()
        for edge in self.graph.edges():
            src = self.name_of(edge.source)
            dst = self.name_of(edge.dest)
            label = f"{src} - {dst} ({edge.line})"
            if edge.line not in self.graph.get_station_lines(src) or \
                    edge.line not in self.graph.get_station_lines(dst):
                report.add_warning(f"connection {label} uses a line not listed for both stations")
            key = (min(src, dst), max(src, dst), edge.line)
            if key in seen:
                report.add_warning(f"duplicate connection {label}")
            seen.add(key)

            # Distance accuracy.
            if edge.distance <= 0:
                report.add_error(f"connection {label} has non-positive distance {edge.distance}")
            elif edge.distance > MAX_REASONABLE_DISTANCE_M:
                report.add_warning(f"connection {label} distance {edge.distance} m looks too large")
            elif edge.distance < MIN_REASONABLE_DISTANCE_M:
                report.add_warning(f"connection {label} distance {edge.distance} m looks too small")

        # Connectivity.
        if self.station_count() > 0:
            visited = {0}
            stack = [0]
            while stack:
                vertex = stack.pop()
                for edge in self.graph.adj(vertex):
                    other = edge.other_end(vertex)
                    if other not in visited:
                        visited.add(other)
                        stack.append(other)
            unreachable = [self.name_of(v) for v in range(self.station_count())
                           if v not in visited]
            if unreachable:
                preview = ", ".join(unreachable[:5])
                report.add_warning(f"{len(unreachable)} station(s) are not connected to the "
                                   f"rest of the network, e.g. {preview}")
        return report
