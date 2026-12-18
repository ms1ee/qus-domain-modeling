"""Data integrity checks for the subway network.

``DataIntegrityChecker`` verifies station coverage of the main lines, the
consistency of connections and the plausibility of distances. It is run by
the ``--check_data`` command-line option.
"""

from subway_network import normalize_line_name


# Main lines that the data set must cover.
REQUIRED_LINES = (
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

MIN_STATIONS_PER_LINE = 3
MIN_DISTANCE_M = 50
MAX_DISTANCE_M = 10000


class IntegrityReport:
    """Collected results of an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True if the check found no errors (warnings are allowed)."""
        return not self.errors

    def format(self):
        """Return a human-readable multi-line summary."""
        lines = ["Data integrity check"]
        lines.append(f"  Errors:   {len(self.errors)}")
        lines.append(f"  Warnings: {len(self.warnings)}")
        for item in self.errors:
            lines.append(f"  [ERROR] {item}")
        for item in self.warnings:
            lines.append(f"  [WARN]  {item}")
        for item in self.info:
            lines.append(f"  [INFO]  {item}")
        lines.append("Result: " + ("PASSED" if self.ok else "FAILED"))
        return "\n".join(lines)


class DataIntegrityChecker:
    """Run coverage, connection and distance checks on a ``SubwayNetwork``."""

    def __init__(self, network):
        self.network = network

    def run(self):
        """Execute all checks and return an ``IntegrityReport``."""
        report = IntegrityReport()
        self.check_coverage(report)
        self.check_connections(report)
        self.check_distances(report)
        return report

    def check_coverage(self, report):
        """Verify that representative main lines are present with stations."""
        if not self.network.station_names():
            report.errors.append("the network contains no stations")
            return
        present = {normalize_line_name(line) for line in self.network.lines()}
        covered = 0
        for required in REQUIRED_LINES:
            if normalize_line_name(required) not in present:
                report.errors.append(f"required line '{required}' is missing from the data")
                continue
            canonical = self.network.resolve_line(required)
            count = len(self.network.stations_on_line(canonical))
            if count < MIN_STATIONS_PER_LINE:
                report.warnings.append(
                    f"line '{canonical}' has only {count} station(s)"
                )
            else:
                covered += 1
        report.info.append(
            f"{covered}/{len(REQUIRED_LINES)} required lines are covered with stations"
        )

    def check_connections(self, report):
        """Verify that connections reference known stations and lines."""
        stations = set(self.network.station_names())
        seen = set()
        for conn in self.network.connections():
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            label = f"{source} - {dest} ({line})"
            if source not in stations:
                report.errors.append(f"connection {label} references unknown station '{source}'")
            if dest not in stations:
                report.errors.append(f"connection {label} references unknown station '{dest}'")
            if source == dest:
                report.errors.append(f"connection {label} joins a station to itself")
                continue
            line_key = normalize_line_name(line)
            for endpoint in (source, dest):
                if endpoint not in stations:
                    continue
                served = {normalize_line_name(item) for item in self.network.lines_of_station(endpoint)}
                if line_key not in served:
                    report.warnings.append(
                        f"station '{endpoint}' is not registered on line '{line}'"
                    )
            key = (frozenset((source, dest)), line_key)
            if key in seen:
                report.warnings.append(f"duplicate connection {label}")
            seen.add(key)

        for station in self.network.station_names():
            number = self.network.station_to_number[station]
            if not self.network.graph.adjacent(number):
                report.warnings.append(f"station '{station}' has no connections")

        components = self.network.graph.connected_components()
        if len(components) > 1:
            report.warnings.append(
                f"the network is split into {len(components)} disconnected components"
            )

    def check_distances(self, report):
        """Verify that distances are positive and within a plausible range."""
        for conn in self.network.connections():
            distance = conn["distance"]
            label = f"{conn['source']} - {conn['dest']} ({conn['line']})"
            if distance <= 0:
                report.errors.append(f"connection {label} has non-positive distance {distance}")
            elif distance < MIN_DISTANCE_M or distance > MAX_DISTANCE_M:
                report.warnings.append(
                    f"connection {label} has an unusual distance of {distance} m"
                )
