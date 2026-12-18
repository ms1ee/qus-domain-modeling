"""Data integrity checks for the subway network (used by --check_data)."""

from __future__ import annotations

from dataclasses import dataclass, field

from network import normalize_line_name

# Main lines that should be represented in the dataset.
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

# Plausible distance range between adjacent stations (meters).
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 8000


@dataclass
class CheckReport:
    """Result of a data integrity check."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_station_coverage(network, report: CheckReport):
    """Verify the dataset is not empty and main lines are represented."""
    if not network.station_names():
        report.errors.append("No stations found in the dataset")
        return
    present = {normalize_line_name(line) for line in network.lines()}
    for line in MAIN_LINES:
        if normalize_line_name(line) not in present:
            report.warnings.append(f"Main line '{line}' is not represented by any station")


def check_connections(network, report: CheckReport):
    """Check connection references, distances, symmetry and line membership."""
    graph = network.graph
    known = set(network.number_to_station)
    seen = set()

    for edge in graph.edges():
        if edge.source not in known or edge.dest not in known:
            report.errors.append(f"Connection references an unknown station: {edge.source} - {edge.dest}")
            continue
        a = network.get_name(edge.source)
        b = network.get_name(edge.dest)
        label = f"{a} <-> {b} ({edge.line})"

        if edge.source == edge.dest:
            report.errors.append(f"Self-loop connection found at '{a}' ({edge.line})")

        if not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
            report.errors.append(f"Non-positive distance for {label}: {edge.distance}")
        elif edge.distance < MIN_REASONABLE_DISTANCE_M or edge.distance > MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(f"Suspicious distance for {label}: {edge.distance} m")

        for station_number, name in ((edge.source, a), (edge.dest, b)):
            if edge.line not in graph.station_lines.get(name, []):
                report.errors.append(
                    f"Station '{name}' is connected on '{edge.line}' but does not list that line"
                )
            if not any(e is edge for e in graph.adj(station_number)):
                report.errors.append(f"Connection {label} is missing from the adjacency list of '{name}'")

        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in seen:
            report.warnings.append(f"Duplicate connection: {label}")
        seen.add(key)

    for number in network.number_to_station:
        name = network.get_name(number)
        if not graph.adj(number):
            report.warnings.append(f"Station '{name}' has no connections")
        for line in graph.station_lines.get(name, []):
            has_line_edge = any(e.line == line for e in graph.adj(number))
            if not has_line_edge:
                report.warnings.append(f"Station '{name}' lists line '{line}' but has no connection on it")


def check_line_continuity(network, report: CheckReport):
    """Warn if the stations of a line form more than one disconnected component."""
    graph = network.graph
    for line in network.lines():
        adjacency = {}
        for edge in graph.edges():
            if edge.line == line:
                adjacency.setdefault(edge.source, set()).add(edge.dest)
                adjacency.setdefault(edge.dest, set()).add(edge.source)
        if not adjacency:
            continue
        remaining = set(adjacency)
        components = 0
        while remaining:
            components += 1
            stack = [remaining.pop()]
            while stack:
                node = stack.pop()
                for nxt in adjacency.get(node, ()):
                    if nxt in remaining:
                        remaining.remove(nxt)
                        stack.append(nxt)
        if components > 1:
            report.warnings.append(f"Line '{line}' is split into {components} disconnected segments")


def run_data_check(network) -> CheckReport:
    """Run all integrity checks and return a report."""
    report = CheckReport()
    check_station_coverage(network, report)
    check_connections(network, report)
    check_line_continuity(network, report)
    return report


def format_check_report(report: CheckReport) -> str:
    """Render a data check report as text."""
    lines = [f"Data integrity check: {'PASSED' if report.ok else 'FAILED'}"]
    lines.append(f"Errors: {len(report.errors)}, Warnings: {len(report.warnings)}")
    for message in report.errors:
        lines.append(f"  [ERROR] {message}")
    for message in report.warnings:
        lines.append(f"  [WARNING] {message}")
    return "\n".join(lines)
