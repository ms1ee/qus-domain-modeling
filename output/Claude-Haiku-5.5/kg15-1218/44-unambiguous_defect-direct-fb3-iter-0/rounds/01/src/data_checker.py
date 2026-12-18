"""Data integrity checks for the subway network (``--check_data``)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import List

# Main lines that must be present in the dataset.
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

# Representative stations that should be present in the network (warnings only).
REPRESENTATIVE_STATIONS = (
    "Xizhimen",
    "Dongzhimen",
    "Fuxingmen",
    "Sihui",
    "Tiananmen East",
)

# Plausibility range for a single inter-station distance, in meters.
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


@dataclass
class DataCheckReport:
    """Outcome of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    info: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


def check_data_integrity(network) -> DataCheckReport:
    """Run coverage, connection and distance checks on a ``SubwayNetwork``."""
    report = DataCheckReport()
    graph = network.graph

    # 1. Coverage of main lines and representative stations.
    known_lines = set(network.line_names())
    for line in REQUIRED_LINES:
        if line not in known_lines:
            report.errors.append(f"Required line '{line}' is missing")
        elif len(network.stations_on_line(line)) < 2:
            report.errors.append(f"Line '{line}' has fewer than two stations")
    for station in REPRESENTATIVE_STATIONS:
        if network.standardize_name(station) is None:
            report.warnings.append(f"Representative station '{station}' is not in the network")

    # 2. Station and connection integrity.
    for number, name in enumerate(network.number_to_station):
        if not graph.adj(number):
            report.errors.append(f"Station '{name}' has no connections")
        if not graph.get_station_lines(name):
            report.errors.append(f"Station '{name}' has no line affiliation")

    seen = set()
    for conn in network.connections:
        a, b, line = conn["source"], conn["dest"], conn["line"]
        if a == b:
            report.errors.append(f"Connection links '{a}' to itself")
            continue
        key = (frozenset((a, b)), line)
        if key in seen:
            report.warnings.append(f"Duplicate connection '{a}' - '{b}' on '{line}'")
        seen.add(key)
        for station in (a, b):
            if network.standardize_name(station) is None:
                report.errors.append(f"Connection references unknown station '{station}'")
            elif line not in graph.get_station_lines(station):
                report.warnings.append(
                    f"Station '{station}' is not registered on line '{line}' of its connection"
                )

    # 3. Distance accuracy.
    for edge in graph.edges():
        if not isinstance(edge.distance, int) or edge.distance <= 0:
            report.errors.append(
                f"Invalid distance {edge.distance!r} between "
                f"'{network.get_station_name(edge.source)}' and "
                f"'{network.get_station_name(edge.dest)}'"
            )
        elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
            report.warnings.append(
                f"Distance {edge.distance} m between "
                f"'{network.get_station_name(edge.source)}' and "
                f"'{network.get_station_name(edge.dest)}' is outside the plausible range"
            )

    # 4. Connectivity of the whole network.
    if network.number_to_station:
        visited = {0}
        queue = deque([0])
        while queue:
            node = queue.popleft()
            for nxt in graph.neighbors(node):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        unreachable = [
            network.get_station_name(n)
            for n in range(len(network.number_to_station))
            if n not in visited
        ]
        if unreachable:
            preview = ", ".join(unreachable[:10])
            report.errors.append(
                f"{len(unreachable)} station(s) are not connected to the network: {preview}"
            )

    report.info.append(f"Stations: {len(network.number_to_station)}")
    report.info.append(f"Connections: {len(network.connections)}")
    report.info.append(f"Lines: {len(network.line_names())}")
    return report


def format_report(report: DataCheckReport) -> str:
    """Render a check report as text."""
    lines = ["Data integrity check"]
    lines.extend(f"  {item}" for item in report.info)
    if report.errors:
        lines.append(f"Errors ({len(report.errors)}):")
        lines.extend(f"  [ERROR] {msg}" for msg in report.errors)
    if report.warnings:
        lines.append(f"Warnings ({len(report.warnings)}):")
        lines.extend(f"  [WARN] {msg}" for msg in report.warnings)
    lines.append("Result: PASSED" if report.ok else "Result: FAILED")
    return "\n".join(lines)


def run_check(network) -> int:
    """Run the integrity check, print the report and return an exit code."""
    report = check_data_integrity(network)
    print(format_report(report))
    return 0 if report.ok else 1
