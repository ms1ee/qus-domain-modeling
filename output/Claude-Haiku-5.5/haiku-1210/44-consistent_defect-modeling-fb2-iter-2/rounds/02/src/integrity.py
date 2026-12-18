"""Data integrity checks for the subway network dataset.

Three groups of checks are run:

1. Station coverage: representative stations of main lines are present and
   served by the expected line.
2. Connection integrity: endpoints exist, lines are served by both endpoints,
   no self-loops, and each connection has a reverse connection.
3. Distance accuracy: distances are numeric, positive and within a plausible
   inter-station range.
"""

from typing import List

from repository import DataRepository

# Representative stations of main lines that must be present in the dataset.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "西单", "四惠"],
    "Line 2": ["西直门", "建国门"],
    "Line 4": ["圆明园"],
    "Line 5": ["宋家庄"],
    "Line 10": ["巴沟"],
    "Line 13": ["回龙观"],
}

MIN_REASONABLE_DISTANCE_M = 0.0
MAX_REASONABLE_DISTANCE_M = 10000.0


class DataIntegrityChecker:
    """Runs integrity checks against a ``DataRepository``.

    Attributes:
        repository: The repository being validated.
        check_passed: True when the last run found no problems.
        error_messages: Problems found by the last run.
    """

    def __init__(self, repository: DataRepository) -> None:
        self.repository = repository
        self.check_passed = False
        self.error_messages: List[str] = []

    def run_checks(self) -> bool:
        """Run every check and return True if no problems were found."""
        self.error_messages = []
        self._check_station_data()
        self._check_station_coverage()
        self._check_connection_integrity()
        self._check_distance_accuracy()
        self.check_passed = not self.error_messages
        return self.check_passed

    def report(self) -> str:
        """Return a human-readable summary of the last run."""
        if self.check_passed:
            return "Data integrity check PASSED: no issues found."
        lines = [f"Data integrity check FAILED with {len(self.error_messages)} issue(s):"]
        lines.extend(f"  - {message}" for message in self.error_messages)
        return "\n".join(lines)

    def _check_station_data(self) -> None:
        """Check for duplicate station names and stations without lines."""
        seen = set()
        for entry in self.repository.stations:
            name = entry["name"]
            if name in seen:
                self.error_messages.append(f"Duplicate station name '{name}'")
            seen.add(name)
            if not entry["lines"]:
                self.error_messages.append(f"Station '{name}' is not served by any line")

    def _check_station_coverage(self) -> None:
        """Check that representative stations of main lines are present."""
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for name in stations:
                if name not in self.repository.station_to_number:
                    self.error_messages.append(f"Representative station '{name}' of {line} is missing")
                elif line not in self.repository.lines_of(name):
                    self.error_messages.append(f"Station '{name}' is not recorded as served by {line}")

    def _check_connection_integrity(self) -> None:
        """Check endpoints, line membership, self-loops and reverse connections."""
        known = self.repository.station_to_number
        pairs = {(conn["source"], conn["dest"]) for conn in self.repository.connections}
        for conn in self.repository.connections:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            label = f"{src} -> {dst} ({line})"
            if src not in known:
                self.error_messages.append(f"Connection {label} references unknown station '{src}'")
                continue
            if dst not in known:
                self.error_messages.append(f"Connection {label} references unknown station '{dst}'")
                continue
            if src == dst:
                self.error_messages.append(f"Connection {label} is a self-loop")
            if line not in self.repository.lines_of(src) or line not in self.repository.lines_of(dst):
                self.error_messages.append(f"Line '{line}' is not served by both endpoints of {label}")
            if (dst, src) not in pairs:
                self.error_messages.append(f"Connection {label} has no reverse connection")

    def _check_distance_accuracy(self) -> None:
        """Check that every distance is numeric and within a plausible range."""
        for conn in self.repository.connections:
            label = f"{conn['source']} -> {conn['dest']} ({conn['line']})"
            try:
                distance = float(conn["distance"])
            except (TypeError, ValueError):
                self.error_messages.append(f"Connection {label} has a non-numeric distance {conn['distance']!r}")
                continue
            if distance <= MIN_REASONABLE_DISTANCE_M:
                self.error_messages.append(f"Connection {label} has a non-positive distance {distance}")
            elif distance > MAX_REASONABLE_DISTANCE_M:
                self.error_messages.append(f"Connection {label} has an implausible distance {distance} m")
