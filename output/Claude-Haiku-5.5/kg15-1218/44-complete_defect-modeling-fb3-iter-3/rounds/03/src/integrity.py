"""Data integrity checks for the subway dataset (triggered by --check_data)."""

from dataclasses import dataclass, field

# Main lines that the dataset must cover.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Maximum plausible length of a single inter-station segment, in meters.
DEFAULT_DISTANCE_TOLERANCE_METERS = 10000.0


@dataclass
class IntegrityIssue:
    """A single finding of the integrity checker."""

    level: str  # "error" or "warning"
    message: str


@dataclass
class IntegrityReport:
    """Collection of integrity findings."""

    issues: list = field(default_factory=list)

    def add_error(self, message):
        self.issues.append(IntegrityIssue("error", message))

    def add_warning(self, message):
        self.issues.append(IntegrityIssue("warning", message))

    @property
    def errors(self):
        return [issue for issue in self.issues if issue.level == "error"]

    @property
    def warnings(self):
        return [issue for issue in self.issues if issue.level == "warning"]

    @property
    def ok(self):
        """True if no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self):
        """Return a human-readable summary of the report."""
        if not self.issues:
            return "Data integrity check passed: no issues found."
        lines = [
            f"Data integrity check: {len(self.errors)} error(s), {len(self.warnings)} warning(s)"
        ]
        for issue in self.issues:
            lines.append(f"  [{issue.level.upper()}] {issue.message}")
        return "\n".join(lines)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class DataIntegrityChecker:
    """Checks coverage, connection integrity, and distance accuracy of the dataset.

    Attributes:
        coverage_required: if True, coverage problems are errors; otherwise warnings.
        distance_tolerance_meters: maximum plausible length of one segment in meters.
        required_lines: lines that must be present in the dataset.
        representative_stations: optional dict line -> station names that must exist.
    """

    def __init__(self, coverage_required=True, distance_tolerance_meters=DEFAULT_DISTANCE_TOLERANCE_METERS,
                 required_lines=None, representative_stations=None):
        self.coverage_required = bool(coverage_required)
        self.distance_tolerance_meters = float(distance_tolerance_meters)
        self.required_lines = list(required_lines) if required_lines is not None else list(MAIN_LINES)
        self.representative_stations = dict(representative_stations or {})

    def check(self, data):
        """Run all checks on the raw dataset dictionary and return an IntegrityReport."""
        report = IntegrityReport()
        if not isinstance(data, dict):
            report.add_error("Dataset must be a JSON object")
            return report
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            report.add_error("Dataset must contain 'stations' and 'connections' lists")
            return report

        station_lines = self._collect_station_lines(stations, report)
        self._check_coverage(station_lines, report)
        self._check_connections(station_lines, connections, report)
        self._check_line_connectivity(station_lines, connections, report)
        return report

    def _coverage_problem(self, report, message):
        if self.coverage_required:
            report.add_error(message)
        else:
            report.add_warning(message)

    def _collect_station_lines(self, stations, report):
        """Build a dict station name -> lines and report malformed or duplicate stations."""
        station_lines = {}
        for index, entry in enumerate(stations):
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                report.add_error(f"Station record #{index} has no valid name")
                continue
            name = entry["name"].strip()
            lines = entry.get("lines", [])
            if not isinstance(lines, list) or not lines:
                report.add_warning(f"Station '{name}' does not belong to any line")
                lines = []
            if name in station_lines:
                report.add_error(f"Station '{name}' is defined more than once")
                continue
            station_lines[name] = [str(line) for line in lines]
        return station_lines

    def _check_coverage(self, station_lines, report):
        """Verify that required main lines and representative stations are present."""
        all_lines = set()
        for lines in station_lines.values():
            all_lines.update(lines)

        for line in self.required_lines:
            if line not in all_lines:
                self._coverage_problem(report, f"Main line '{line}' is not covered by the dataset")

        for line, names in self.representative_stations.items():
            for name in names:
                if name not in station_lines:
                    self._coverage_problem(
                        report, f"Representative station '{name}' of '{line}' is missing"
                    )

    def _check_connections(self, station_lines, connections, report):
        """Check endpoints, line membership, distances, and duplicates of connections."""
        known_lines = set()
        for lines in station_lines.values():
            known_lines.update(lines)
        seen = set()

        for index, conn in enumerate(connections):
            label = f"connection #{index}"
            if not isinstance(conn, dict):
                report.add_error(f"{label} is not an object")
                continue
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            distance = conn.get("distance")

            endpoints_ok = True
            for station in (src, dst):
                if station not in station_lines:
                    report.add_error(f"{label}: station '{station}' is not defined")
                    endpoints_ok = False
            if src is not None and src == dst:
                report.add_error(f"{label}: connection links station '{src}' to itself")
            if line not in known_lines:
                report.add_error(f"{label}: line '{line}' is not a known line")
            if endpoints_ok:
                for station in (src, dst):
                    if line not in station_lines[station]:
                        report.add_error(
                            f"{label}: station '{station}' is not served by line '{line}'"
                        )

            if not _is_number(distance) or distance <= 0:
                report.add_error(f"{label}: distance must be a positive number of meters")
            elif distance > self.distance_tolerance_meters:
                report.add_error(
                    f"{label}: distance {distance} m exceeds the tolerance "
                    f"of {self.distance_tolerance_meters} m"
                )

            key = (min(str(src), str(dst)), max(str(src), str(dst)), line)
            if key in seen:
                report.add_warning(f"{label}: duplicate connection {src} - {dst} on '{line}'")
            seen.add(key)

    def _check_line_connectivity(self, station_lines, connections, report):
        """Verify that the stations of each line form one connected segment."""
        all_lines = set()
        for lines in station_lines.values():
            all_lines.update(lines)

        for line in sorted(all_lines):
            members = [name for name, lines in station_lines.items() if line in lines]
            parent = {name: name for name in members}

            def find(node):
                while parent[node] != node:
                    parent[node] = parent[parent[node]]
                    node = parent[node]
                return node

            for conn in connections:
                if not isinstance(conn, dict) or conn.get("line") != line:
                    continue
                src, dst = conn.get("source"), conn.get("dest")
                if src in parent and dst in parent:
                    parent[find(src)] = find(dst)

            roots = {find(name) for name in members}
            if len(roots) > 1:
                report.add_error(
                    f"Line '{line}' is disconnected: it forms {len(roots)} separate segments"
                )
