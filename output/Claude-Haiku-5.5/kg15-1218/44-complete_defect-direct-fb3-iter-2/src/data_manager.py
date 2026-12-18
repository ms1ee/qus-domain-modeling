"""Data management: integrity checks and data update operations."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Set, Tuple

from src.models import SubwayNetwork

# Main lines that must be represented in the dataset (PRD section 4.1).
MAIN_LINES: Tuple[str, ...] = (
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

# Representative stations expected on some main lines (missing ones are warnings).
REPRESENTATIVE_STATIONS: Dict[str, Tuple[str, ...]] = {
    "Line 1": ("苹果园", "天安门东"),
    "Line 2": ("西直门", "东直门"),
    "Line 10": ("国贸",),
}

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class IntegrityReport:
    """Collects errors and warnings produced by integrity checks."""

    def __init__(self) -> None:
        self.errors: List[str] = []
        self.warnings: List[str] = []

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_text(self) -> str:
        lines = ["Data integrity check"]
        if not self.errors and not self.warnings:
            lines.append("  All checks passed.")
        for error in self.errors:
            lines.append(f"  [ERROR] {error}")
        for warning in self.warnings:
            lines.append(f"  [WARN]  {warning}")
        lines.append(f"Result: {'PASSED' if self.ok else 'FAILED'}")
        return "\n".join(lines)


def check_station_coverage(network: SubwayNetwork, report: IntegrityReport) -> None:
    """Verify that main lines and representative stations are present."""
    present_lines = set(network.all_lines())
    for line in MAIN_LINES:
        if line not in present_lines:
            report.errors.append(f"main line '{line}' is missing from the network")
            continue
        if len(network.line_stations.get(line, [])) < 2:
            report.errors.append(f"main line '{line}' has fewer than two stations")
        for station in REPRESENTATIVE_STATIONS.get(line, ()):
            if not network.has_station(station):
                report.warnings.append(
                    f"representative station '{station}' of '{line}' is not in the network"
                )


def check_connection_integrity(
    data: Mapping[str, Any], network: SubwayNetwork, report: IntegrityReport
) -> None:
    """Verify connection references, line consistency, duplicates and connectivity."""
    raw_station_lines: Dict[str, Set[str]] = {}
    for station in data.get("stations", []):
        raw_station_lines.setdefault(station["name"], set()).update(station.get("lines", []))

    seen: Set[Tuple[str, str, str]] = set()
    for index, conn in enumerate(data.get("connections", [])):
        source = conn.get("source")
        dest = conn.get("dest")
        line = conn.get("line")
        label = f"connection #{index} ({source} - {dest}, {line})"
        if source == dest:
            report.errors.append(f"{label} is a self-loop")
            continue
        for endpoint in (source, dest):
            if endpoint not in raw_station_lines:
                report.errors.append(f"{label} references unknown station '{endpoint}'")
            elif line not in raw_station_lines[endpoint]:
                report.warnings.append(
                    f"{label}: station '{endpoint}' is not listed as serving '{line}'"
                )
        key = (min(str(source), str(dest)), max(str(source), str(dest)), str(line))
        if key in seen:
            report.errors.append(f"duplicate {label}")
        seen.add(key)

    for name in network.all_stations():
        if not network.graph.neighbors(network.get_number(name)):
            report.warnings.append(f"station '{name}' has no connections")

    stations = network.all_stations()
    if stations:
        start = network.get_number(stations[0])
        visited = {start}
        stack = [start]
        while stack:
            node = stack.pop()
            for edge in network.graph.neighbors(node):
                nxt = edge.other(node)
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        unreachable = [
            name
            for name in stations
            if network.graph.neighbors(network.get_number(name))
            and network.get_number(name) not in visited
        ]
        if unreachable:
            report.errors.append(
                f"network is disconnected: {len(unreachable)} station(s) unreachable "
                f"from '{stations[0]}'"
            )


def check_distance_accuracy(data: Mapping[str, Any], report: IntegrityReport) -> None:
    """Verify that distances are positive integers within a plausible range."""
    for index, conn in enumerate(data.get("connections", [])):
        distance = conn.get("distance")
        label = f"connection #{index} ({conn.get('source')} - {conn.get('dest')})"
        if isinstance(distance, bool) or not isinstance(distance, int):
            report.errors.append(f"{label} has non-integer distance {distance!r}")
            continue
        if distance <= 0:
            report.errors.append(f"{label} has non-positive distance {distance}")
        elif not MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(
                f"{label} distance {distance} m is outside the plausible range "
                f"[{MIN_REASONABLE_DISTANCE_M}, {MAX_REASONABLE_DISTANCE_M}] m"
            )


def run_integrity_check(
    data: Mapping[str, Any], network: Optional[SubwayNetwork] = None
) -> IntegrityReport:
    """Run all integrity checks and return the report."""
    if network is None:
        network = SubwayNetwork.from_data(data)
    report = IntegrityReport()
    check_station_coverage(network, report)
    check_connection_integrity(data, network, report)
    check_distance_accuracy(data, report)
    return report


# ----- data update operations ---------------------------------------------------

def network_to_data(network: SubwayNetwork) -> Dict[str, Any]:
    """Export the network back into the subway_data.json structure."""
    stations = [
        {"name": name, "lines": network.lines_of(name)} for name in network.all_stations()
    ]
    connections = [
        {
            "source": network.get_name(edge.source),
            "dest": network.get_name(edge.dest),
            "distance": edge.distance,
            "line": edge.line,
        }
        for edge in network.graph.edges()
    ]
    return {"stations": stations, "connections": connections}


def add_line(
    network: SubwayNetwork, line_name: str, stations: List[str], distances: List[int]
) -> None:
    """Add a new line (see ``SubwayNetwork.add_line``)."""
    network.add_line(line_name, stations, distances)


def modify_station(
    network: SubwayNetwork,
    old_name: str,
    new_name: Optional[str] = None,
    lines: Optional[List[str]] = None,
) -> None:
    """Rename a station and/or replace its lines."""
    network.modify_station(old_name, new_name, lines)


def update_distance(
    network: SubwayNetwork,
    a_name: str,
    b_name: str,
    distance: int,
    line: Optional[str] = None,
) -> int:
    """Update the distance between two adjacent stations; returns edges updated."""
    return network.update_distance(a_name, b_name, distance, line)
