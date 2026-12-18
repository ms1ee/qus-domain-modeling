"""Data integrity checks for the subway network.

Checks main-line coverage, connection consistency (reference validity,
duplicates, connectivity) and distance plausibility.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .models import SubwayNetwork, normalize_name

# Main lines that must be present, with accepted names (English or Chinese).
MAIN_LINE_ALIASES: dict[str, tuple[str, ...]] = {
    "Line 1": ("Line 1", "1号线"),
    "Line 2": ("Line 2", "2号线"),
    "Line 4": ("Line 4", "4号线"),
    "Line 5": ("Line 5", "5号线"),
    "Line 6": ("Line 6", "6号线"),
    "Line 8": ("Line 8", "8号线"),
    "Line 10": ("Line 10", "10号线"),
    "Line 13": ("Line 13", "13号线"),
    "Line 14": ("Line 14", "14号线"),
    "Line 15": ("Line 15", "15号线"),
    "Changping Line": ("Changping Line", "昌平线"),
    "Yizhuang Line": ("Yizhuang Line", "亦庄线"),
    "Fangshan Line": ("Fangshan Line", "房山线"),
    "Airport Line": ("Airport Line", "机场线"),
}

MIN_STATIONS_PER_MAIN_LINE = 2
MIN_REASONABLE_DISTANCE_M = 50.0
MAX_REASONABLE_DISTANCE_M = 10000.0


@dataclass
class IntegrityReport:
    """Result of an integrity check.

    Attributes:
        errors: Problems that make the data unusable.
        warnings: Suspicious but tolerated issues.
    """

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True if no errors were found."""
        return not self.errors


class DataIntegrityChecker:
    """Runs integrity checks against a loaded ``SubwayNetwork``."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network
        self.report = IntegrityReport()

    def run(self) -> IntegrityReport:
        """Run every check and return the combined report."""
        self.report = IntegrityReport()
        self.check_coverage()
        self.check_connections()
        self.check_distances()
        return self.report

    def _find_line(self, aliases: tuple[str, ...]) -> str | None:
        wanted = {normalize_name(alias) for alias in aliases}
        for name in self.network.lines:
            if name in aliases or normalize_name(name) in wanted:
                return name
        return None

    def check_coverage(self) -> None:
        """Verify that representative main lines and stations are present."""
        if not self.network.stations:
            self.report.errors.append("No stations were loaded")
        for label, aliases in MAIN_LINE_ALIASES.items():
            line_name = self._find_line(aliases)
            if line_name is None:
                self.report.errors.append(f"Main line '{label}' is missing from the data")
                continue
            count = len(self.network.lines[line_name].station_sequence)
            if count < MIN_STATIONS_PER_MAIN_LINE:
                self.report.errors.append(
                    f"Main line '{label}' has only {count} station(s)"
                )
        for message in self.network.load_warnings:
            self.report.errors.append(f"Data load problem: {message}")

    def check_connections(self) -> None:
        """Verify connection references, duplicates, line consistency and connectivity."""
        seen: set[tuple[str, str, str]] = set()
        number_to_name = self.network.number_to_station
        for edge in self.network.graph.edges():
            name_a = number_to_name.get(edge.source)
            name_b = number_to_name.get(edge.dest)
            if name_a is None or name_b is None:
                self.report.errors.append(f"Connection references unknown station: {edge!r}")
                continue
            key = (min(name_a, name_b), max(name_a, name_b), edge.line)
            if key in seen:
                self.report.errors.append(
                    f"Duplicate connection {name_a} - {name_b} on '{edge.line}'"
                )
            seen.add(key)
            for station_name in (name_a, name_b):
                if edge.line not in self.network.get_station_lines(station_name):
                    self.report.warnings.append(
                        f"Station '{station_name}' does not list line '{edge.line}'"
                    )

        vertices = self.network.graph.vertices()
        if vertices:
            visited = {vertices[0]}
            queue = deque([vertices[0]])
            while queue:
                current = queue.popleft()
                for edge in self.network.graph.adjacent(current):
                    nxt = edge.other(current)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            for vertex in vertices:
                if vertex not in visited:
                    self.report.errors.append(
                        f"Station '{number_to_name.get(vertex, vertex)}' is not connected to the network"
                    )

    def check_distances(self) -> None:
        """Verify that distances are positive and within plausible bounds."""
        number_to_name = self.network.number_to_station
        for edge in self.network.graph.edges():
            label = (
                f"{number_to_name.get(edge.source, edge.source)} - "
                f"{number_to_name.get(edge.dest, edge.dest)} ({edge.line})"
            )
            if edge.distance <= 0:
                self.report.errors.append(f"Non-positive distance on {label}")
            elif not (MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M):
                self.report.warnings.append(
                    f"Distance {edge.distance:.0f} m on {label} is outside the plausible range"
                )


def format_integrity_report(report: IntegrityReport) -> str:
    """Render an integrity report as console text."""
    lines = ["Data integrity check", "-" * 40]
    if report.errors:
        lines.append(f"Errors ({len(report.errors)}):")
        lines.extend(f"  - {msg}" for msg in report.errors)
    else:
        lines.append("Errors: none")
    if report.warnings:
        lines.append(f"Warnings ({len(report.warnings)}):")
        lines.extend(f"  - {msg}" for msg in report.warnings)
    else:
        lines.append("Warnings: none")
    lines.append("Result: " + ("PASSED" if report.ok else "FAILED"))
    return "\n".join(lines)
