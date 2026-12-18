"""Data integrity checks for the subway network (triggered by --check_data)."""

from dataclasses import dataclass, field
from collections import deque

# Representative stations that must be present for each main line.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "四惠东"],
    "Line 2": ["西直门", "东直门"],
    "Line 4": ["北京南站"],
    "Line 5": ["宋家庄"],
    "Line 10": ["国贸"],
    "Line 13": ["回龙观"],
}
# Plausible range of distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 5000
MAX_LISTED_ITEMS = 10


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


def _check_coverage(network, report):
    """Verify that representative stations and main lines are present."""
    station_names = set(network.station_names())
    line_names = set(network.line_names())
    for line, stations in REPRESENTATIVE_STATIONS.items():
        if line not in line_names:
            report.warnings.append(f"main line '{line}' is not present in the data")
        for station in stations:
            if station not in station_names:
                report.warnings.append(
                    f"representative station '{station}' of '{line}' is missing")


def _check_connections(network, report):
    """Verify connection integrity and distance accuracy."""
    declared = network.declared_stations()
    pair_info = {}   # frozenset(pair) -> (distance, line) of first record
    seen_keys = set()

    for conn in network.connections():
        src, dst = conn["source"], conn["dest"]
        distance, line = conn["distance"], conn["line"]
        label = f"connection {src} -> {dst} ({line})"

        if src == dst:
            report.errors.append(f"{label}: source equals destination")
        if not isinstance(distance, int) or distance <= 0:
            report.errors.append(f"{label}: distance must be a positive integer")
        elif not MIN_PLAUSIBLE_DISTANCE <= distance <= MAX_PLAUSIBLE_DISTANCE:
            report.warnings.append(
                f"{label}: distance {distance} m is outside the plausible range "
                f"{MIN_PLAUSIBLE_DISTANCE}-{MAX_PLAUSIBLE_DISTANCE} m")

        for name in (src, dst):
            if name not in declared:
                report.errors.append(
                    f"{label}: station '{name}' is not declared in the station list")
            elif line not in network.station_lines(name):
                report.errors.append(
                    f"{label}: line '{line}' is not listed for station '{name}'")

        pair = frozenset((src, dst))
        dup_key = (pair, line)
        if dup_key in seen_keys:
            report.warnings.append(f"{label}: duplicate connection record")
        seen_keys.add(dup_key)

        if pair in pair_info:
            first_distance, _ = pair_info[pair]
            if first_distance != distance:
                report.warnings.append(
                    f"{label}: distance {distance} m conflicts with "
                    f"earlier record {first_distance} m")
        else:
            pair_info[pair] = (distance, line)


def _check_graph(network, report):
    """Verify that stations are connected and none is isolated."""
    graph = network.graph
    isolated = [name for name in network.station_names()
                if not graph.adjacent(network.number_of(name))]
    for name in isolated[:MAX_LISTED_ITEMS]:
        report.warnings.append(f"station '{name}' has no connections")
    if len(isolated) > MAX_LISTED_ITEMS:
        report.warnings.append(f"{len(isolated) - MAX_LISTED_ITEMS} more isolated stations")

    nodes = graph.nodes()
    if not nodes:
        report.errors.append("network contains no stations")
        return
    visited = {nodes[0]}
    queue = deque([nodes[0]])
    while queue:
        node = queue.popleft()
        for edge in graph.adjacent(node):
            nxt = edge.other(node)
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    unreachable = [network.name_of(n) for n in nodes if n not in visited]
    for name in unreachable[:MAX_LISTED_ITEMS]:
        report.warnings.append(f"station '{name}' is not connected to the main network")
    if len(unreachable) > MAX_LISTED_ITEMS:
        report.warnings.append(
            f"{len(unreachable) - MAX_LISTED_ITEMS} more stations are not connected")


def check_network(network):
    """Run all integrity checks and return an IntegrityReport."""
    report = IntegrityReport()
    _check_coverage(network, report)
    _check_connections(network, report)
    _check_graph(network, report)
    return report


def format_integrity_report(report):
    """Render an IntegrityReport as console text."""
    lines = ["Data integrity check", "-" * 40]
    for message in report.errors:
        lines.append(f"ERROR: {message}")
    for message in report.warnings:
        lines.append(f"WARNING: {message}")
    lines.append("-" * 40)
    lines.append(f"Errors: {len(report.errors)}, warnings: {len(report.warnings)}")
    lines.append("Result: PASSED" if report.ok else "Result: FAILED")
    return "\n".join(lines)
