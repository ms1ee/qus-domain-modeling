"""Data integrity checks for the subway network.

Checks performed:
    * station coverage: main lines and representative stations are present
    * connection integrity: endpoints exist, no self-loops or duplicates,
      connection lines are served by both endpoints, network is connected
    * distance accuracy: distances are positive and within plausible bounds
"""

from collections import deque
from dataclasses import dataclass, field

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# (line, representative station) pairs used to verify coverage.
REPRESENTATIVE_STATIONS = (
    ("Line 1", "Pingguoyuan"),
    ("Line 2", "Xizhimen"),
    ("Line 4", "Xizhimen"),
    ("Line 5", "Songjiazhuang"),
    ("Line 13", "Xizhimen"),
)

MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 5000


@dataclass
class IntegrityReport:
    """Outcome of the integrity checks.

    Attributes:
        errors: Problems that make the data unreliable.
        warnings: Suspicious items that should be reviewed.
    """

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def is_ok(self):
        """True if no errors were found."""
        return not self.errors

    def render(self):
        """Return a printable summary of the report."""
        lines = ["Data integrity check"]
        lines.append(f"Errors: {len(self.errors)}")
        for item in self.errors:
            lines.append(f"  [ERROR] {item}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"  [WARN] {item}")
        lines.append("Result: " + ("PASSED" if self.is_ok else "FAILED"))
        return "\n".join(lines)


def check_station_coverage(network, report):
    """Verify that main lines and representative stations are present."""
    available_lines = set(network.line_names())
    for line in MAIN_LINES:
        if line not in available_lines:
            report.warnings.append(f"Main line '{line}' has no connections in the dataset")
    for line, station in REPRESENTATIVE_STATIONS:
        if not network.has_station(station):
            report.warnings.append(f"Representative station '{station}' ({line}) is missing")
        elif line not in network.lines_of(station):
            report.warnings.append(f"Station '{station}' is not recorded as served by {line}")


def check_connection_integrity(network, report):
    """Verify connection endpoints, duplicates, line membership and connectivity."""
    seen = set()
    for conn in network.connections():
        source, dest, line = conn["source"], conn["dest"], conn["line"]
        if source == dest:
            report.errors.append(f"Connection on '{line}' starts and ends at '{source}'")
            continue
        for name in (source, dest):
            if not network.has_station(name):
                report.errors.append(f"Connection endpoint '{name}' is not a known station")
            elif line not in network.lines_of(name):
                report.errors.append(
                    f"Station '{name}' is connected by '{line}' but is not recorded on that line"
                )
        key = (frozenset((source, dest)), line)
        if key in seen:
            report.warnings.append(f"Duplicate connection {source} - {dest} on '{line}'")
        seen.add(key)

    graph = network.graph
    vertices = graph.vertices()
    if vertices:
        visited = {vertices[0]}
        queue = deque([vertices[0]])
        while queue:
            current = queue.popleft()
            for edge in graph.adj(current):
                if edge.dest not in visited:
                    visited.add(edge.dest)
                    queue.append(edge.dest)
        unreachable = len(vertices) - len(visited)
        if unreachable:
            report.warnings.append(f"{unreachable} station(s) are not connected to the main network")


def check_distance_accuracy(network, report):
    """Verify that distances are positive and within plausible bounds."""
    for conn in network.connections():
        distance = conn["distance"]
        label = f"{conn['source']} - {conn['dest']} ({conn['line']})"
        if not isinstance(distance, (int, float)) or distance <= 0:
            report.errors.append(f"Invalid distance {distance!r} for {label}")
        elif distance < MIN_PLAUSIBLE_DISTANCE_M or distance > MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(f"Distance {distance} m for {label} is outside the plausible range")


def check_data_integrity(network):
    """Run all integrity checks and return an ``IntegrityReport``."""
    report = IntegrityReport()
    check_station_coverage(network, report)
    check_connection_integrity(network, report)
    check_distance_accuracy(network, report)
    return report
