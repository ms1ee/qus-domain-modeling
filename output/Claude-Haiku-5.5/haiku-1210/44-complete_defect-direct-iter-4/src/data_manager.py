"""Data integrity checks for the subway network (triggered by --check_data)."""

from __future__ import annotations

from models import normalize_line_name
from network import SubwayNetwork

# Main lines whose presence in the data is mandatory.
MAIN_LINES: tuple[str, ...] = (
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

# Representative stations expected on some main lines (missing ones only produce warnings).
REPRESENTATIVE_STATIONS: dict[str, tuple[str, ...]] = {
    "Line 1": ("苹果园", "国贸"),
    "Line 2": ("西直门", "建国门"),
    "Line 4": ("圆明园",),
    "Line 5": ("宋家庄",),
    "Line 13": ("回龙观",),
}

# Plausible inter-station distance range in meters (outside it -> warning).
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 6000


class IntegrityReport:
    """Collects errors and warnings produced by the integrity checks."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def add_error(self, message: str) -> None:
        self.errors.append(message)

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)

    def is_ok(self) -> bool:
        """Return True if no errors were found (warnings do not fail the check)."""
        return not self.errors

    def format(self) -> str:
        """Return a human-readable summary of the report."""
        lines = ["Data integrity check"]
        lines.append("-" * 40)
        if self.errors:
            lines.append(f"Errors ({len(self.errors)}):")
            lines.extend(f"  [ERROR] {item}" for item in self.errors)
        else:
            lines.append("Errors: none")
        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            lines.extend(f"  [WARN]  {item}" for item in self.warnings)
        else:
            lines.append("Warnings: none")
        lines.append("-" * 40)
        lines.append("Result: PASSED" if self.is_ok() else "Result: FAILED")
        return "\n".join(lines)


def check_data_integrity(network: SubwayNetwork) -> IntegrityReport:
    """Run coverage, connection and distance checks on the network."""
    report = IntegrityReport()
    graph = network.graph
    declared: dict[str, set[str]] = {
        name: {normalize_line_name(line) for line in network.station_lines(name)}
        for name in network.stations()
    }

    # 1. Station data coverage -------------------------------------------------
    present_lines = set()
    for norm_set in declared.values():
        present_lines.update(norm_set)
    for line in MAIN_LINES:
        norm = normalize_line_name(line)
        if norm not in present_lines:
            report.add_error(f"main line '{line}' is missing from station data")
            continue
        if len(network.stations_on_line(line)) < 2:
            report.add_warning(f"main line '{line}' has fewer than two stations")
    for line, representatives in REPRESENTATIVE_STATIONS.items():
        for station in representatives:
            if network.resolve_station_name(station) is None:
                report.add_warning(f"representative station '{station}' of {line} not found")

    # 2. Connection integrity ---------------------------------------------------
    for record in network.invalid_connections:
        report.add_error(f"invalid connection record skipped: {record}")

    edge_lines_per_station: dict[int, set[str]] = {}
    duplicate_keys: dict[tuple[int, int, str], int] = {}
    for edge in graph.edges():
        src_name = network.number_to_station[edge.source]
        dst_name = network.number_to_station[edge.dest]
        norm_line = normalize_line_name(edge.line)
        edge_lines_per_station.setdefault(edge.source, set()).add(norm_line)
        edge_lines_per_station.setdefault(edge.dest, set()).add(norm_line)

        for name in (src_name, dst_name):
            if norm_line not in declared.get(name, set()):
                report.add_error(
                    f"connection {src_name} - {dst_name} is on '{edge.line}' "
                    f"but station '{name}' does not list that line"
                )

        pair = (min(edge.source, edge.dest), max(edge.source, edge.dest), norm_line)
        duplicate_keys[pair] = duplicate_keys.get(pair, 0) + 1

        # 3. Distance accuracy checks ----------------------------------------
        if edge.distance <= 0:
            report.add_error(f"connection {src_name} - {dst_name} has non-positive distance")
        elif edge.distance < MIN_PLAUSIBLE_DISTANCE_M or edge.distance > MAX_PLAUSIBLE_DISTANCE_M:
            report.add_warning(
                f"connection {src_name} - {dst_name} on '{edge.line}' has implausible "
                f"distance {edge.distance} m"
            )

    for (u, v, norm_line), count in duplicate_keys.items():
        if count > 1:
            report.add_warning(
                f"duplicate connection {network.number_to_station[u]} - "
                f"{network.number_to_station[v]} on line '{norm_line}' ({count} entries)"
            )

    for name in network.stations():
        number = network.station_to_number[name]
        if not graph.adj(number):
            report.add_error(f"station '{name}' has no connections")
            continue
        for norm_line in declared.get(name, set()):
            if norm_line not in edge_lines_per_station.get(number, set()):
                report.add_warning(f"station '{name}' lists a line with no connection on it")

    # 4. Network connectivity ---------------------------------------------------
    vertices = graph.vertices()
    if vertices:
        seen = {vertices[0]}
        stack = [vertices[0]]
        while stack:
            vertex = stack.pop()
            for edge in graph.adj(vertex):
                other = edge.other(vertex)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        for vertex in vertices:
            if vertex not in seen:
                report.add_error(
                    f"station '{network.number_to_station[vertex]}' is not connected to the network"
                )
    return report
