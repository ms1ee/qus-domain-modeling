"""Data integrity checks for the subway dataset.

Checks performed:
    * coverage: main lines exist and contain stations;
    * connections: endpoints exist, lines are served by both endpoints,
      no self-loops or duplicates, and the whole network is connected;
    * distances: positive numbers within a plausible range.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import List

from subway_network import SubwayNetwork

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

MIN_REASONABLE_DISTANCE_M = 50
MAX_REASONABLE_DISTANCE_M = 10000
MAX_LISTED_NAMES = 10


@dataclass
class IntegrityReport:
    """Result of an integrity check.

    Attributes:
        errors: Problems that make the data unusable.
        warnings: Suspicious data that does not block usage.
    """

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True if no errors were found."""
        return not self.errors


def check_integrity(network: SubwayNetwork) -> IntegrityReport:
    """Run all integrity checks on a subway network."""
    report = IntegrityReport()
    _check_coverage(network, report)
    _check_connections(network, report)
    _check_distances(network, report)
    return report


def _check_coverage(network: SubwayNetwork, report: IntegrityReport) -> None:
    """Verify that the main lines are present and contain stations."""
    if not network.data.get("stations"):
        report.errors.append("No stations are defined in the dataset")
    available = set(network.line_names())
    for line in REQUIRED_LINES:
        if line not in available:
            report.errors.append(f"Main line '{line}' is missing from the dataset")
        elif len(network.stations_on_line(line)) < 2:
            report.errors.append(f"Main line '{line}' has fewer than two stations")
    for station in network.data.get("stations", []):
        if not station.get("lines"):
            report.warnings.append(f"Station '{station.get('name')}' is not assigned to any line")


def _check_connections(network: SubwayNetwork, report: IntegrityReport) -> None:
    """Verify connection endpoints, line consistency, duplicates and connectivity."""
    raw_lines = {
        st.get("name"): set(st.get("lines", [])) for st in network.data.get("stations", [])
    }
    seen = set()
    for index, conn in enumerate(network.data.get("connections", []), start=1):
        missing = [key for key in ("source", "dest", "distance", "line") if key not in conn]
        if missing:
            report.errors.append(
                f"Connection #{index} is missing fields: {', '.join(missing)}"
            )
            continue
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        for endpoint in (src, dst):
            if endpoint not in raw_lines:
                report.errors.append(
                    f"Connection #{index} references unknown station '{endpoint}'"
                )
            elif line not in raw_lines[endpoint]:
                report.errors.append(
                    f"Station '{endpoint}' does not serve line '{line}' (connection #{index})"
                )
        if src == dst:
            report.errors.append(f"Connection #{index} is a self-loop at '{src}'")
        key = (min(str(src), str(dst)), max(str(src), str(dst)), str(line))
        if key in seen:
            report.warnings.append(
                f"Duplicate connection between '{src}' and '{dst}' on '{line}'"
            )
        seen.add(key)

    names = network.station_names()
    if names:
        start = network.station_number(names[0])
        reached = {start}
        queue = deque([start])
        while queue:
            vertex = queue.popleft()
            for edge in network.graph.adjacent(vertex):
                if edge.dest not in reached:
                    reached.add(edge.dest)
                    queue.append(edge.dest)
        unreachable = [
            network.station_name(v) for v in network.graph.vertices() if v not in reached
        ]
        if unreachable:
            shown = ", ".join(unreachable[:MAX_LISTED_NAMES])
            report.errors.append(
                f"{len(unreachable)} station(s) are not connected to the network: {shown}"
            )


def _check_distances(network: SubwayNetwork, report: IntegrityReport) -> None:
    """Verify that distances are positive and within a plausible range."""
    for index, conn in enumerate(network.data.get("connections", []), start=1):
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            report.errors.append(f"Connection #{index} has an invalid distance {distance!r}")
        elif distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(
                f"Connection #{index} distance {distance} m is outside the expected range "
                f"[{MIN_REASONABLE_DISTANCE_M}, {MAX_REASONABLE_DISTANCE_M}] m"
            )


def format_report(report: IntegrityReport) -> str:
    """Render an integrity report as human-readable text."""
    lines = ["Data integrity check: " + ("PASSED" if report.ok else "FAILED")]
    for message in report.errors:
        lines.append(f"  ERROR: {message}")
    for message in report.warnings:
        lines.append(f"  WARNING: {message}")
    if report.ok and not report.warnings:
        lines.append("  No issues found.")
    return "\n".join(lines)
