"""Data integrity checks for the subway network (triggered by --check_data)."""

from datetime import datetime

# Representative main lines that must be present in the network data.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range for distances between adjacent stations, in meters.
MIN_REASONABLE_DISTANCE_M = 100.0
MAX_REASONABLE_DISTANCE_M = 10000.0


def _normalize_line(name):
    """Normalise a line name for case-insensitive comparison."""
    return " ".join(str(name).split()).lower()


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks against a SubwaySystem.

    Attributes:
        system: The SubwaySystem being validated.
        checked_at: ISO timestamp of the last run.
        passed: True when the last run produced no errors.
        errors: list of error messages.
        warnings: list of warning messages.
    """

    def __init__(self, system):
        self.system = system
        self.checked_at = None
        self.passed = False
        self.errors = []
        self.warnings = []

    def run(self):
        """Execute all checks and return True when no errors were found."""
        self.errors = []
        self.warnings = []
        self.checked_at = datetime.now().isoformat(timespec="seconds")
        self._check_coverage()
        self._check_connections()
        self._check_distances()
        self.passed = not self.errors
        return self.passed

    def _check_coverage(self):
        """Verify that representative main lines and stations are covered."""
        if not self.system.stations:
            self.errors.append("Network contains no stations")
        present = {_normalize_line(line) for line in self.system.all_lines()}
        for line in REQUIRED_LINES:
            if _normalize_line(line) not in present:
                self.warnings.append(f"Representative line '{line}' is not present in the network data")
        for line in self.system.all_lines():
            names_on_line = {st["name"] for st in self.system.stations if line in st["lines"]}
            if len(names_on_line) < 2:
                self.warnings.append(f"Line '{line}' has fewer than two stations")

    def _check_connections(self):
        """Verify connection endpoints, reverse links, duplicates and line consistency."""
        raw_names = {st["name"] for st in self.system.stations}
        directed = {(c["source"], c["dest"]) for c in self.system.connections}
        seen = set()
        connected = set()
        for index, c in enumerate(self.system.connections, 1):
            src, dst, line = c["source"], c["dest"], c["line"]
            label = f"connection #{index} ({src} -> {dst}, line {line})"
            if src not in raw_names:
                self.errors.append(f"{label}: source station is not in the station list")
            if dst not in raw_names:
                self.errors.append(f"{label}: destination station is not in the station list")
            if src and src == dst:
                self.errors.append(f"{label}: connection links a station to itself")
            if src in raw_names and dst in raw_names:
                connected.update((src, dst))
            if (dst, src) not in directed:
                self.warnings.append(f"{label}: reverse direction is not listed")
            key = (src, dst, line)
            if key in seen:
                self.warnings.append(f"{label}: duplicate connection")
            seen.add(key)
            if src in raw_names and line not in self.system.lines_of(src):
                self.warnings.append(f"{label}: line is not listed for source station")
        for name in sorted(raw_names - connected):
            self.warnings.append(f"Station '{name}' has no connections")

    def _check_distances(self):
        """Verify that every distance is numeric, positive and plausible."""
        for index, c in enumerate(self.system.connections, 1):
            label = f"connection #{index} ({c['source']} -> {c['dest']})"
            try:
                value = float(c["distance"])
            except (TypeError, ValueError):
                self.errors.append(f"{label}: distance is not numeric: {c['distance']!r}")
                continue
            if value <= 0:
                self.errors.append(f"{label}: distance must be positive, got {value}")
            elif value < MIN_REASONABLE_DISTANCE_M or value > MAX_REASONABLE_DISTANCE_M:
                self.warnings.append(f"{label}: distance {value} m is outside the plausible range")

    def report(self):
        """Return a human-readable summary of the last run."""
        status = "PASSED" if self.passed else "FAILED"
        lines = [
            "Data integrity check",
            f"Checked at: {self.checked_at}",
            f"Result: {status}",
            f"Stations: {len(self.system.stations)}",
            f"Connections: {len(self.system.connections)}",
            f"Lines: {len(self.system.all_lines())}",
            f"Errors: {len(self.errors)}",
        ]
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for message in self.warnings:
            lines.append(f"  [WARN] {message}")
        return "\n".join(lines)
