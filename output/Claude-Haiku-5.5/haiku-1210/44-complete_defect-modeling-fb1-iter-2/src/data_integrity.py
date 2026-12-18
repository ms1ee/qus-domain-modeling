"""Data integrity checks for the subway dataset (used by ``--check_data``)."""

from collections import Counter, deque
from dataclasses import dataclass, field
from typing import List, Optional

import data_loader
from models import SubwayNetwork

#: Representative main lines that must be covered by the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_STATIONS_PER_LINE = 2
MIN_SEGMENT_DISTANCE_M = 100
MAX_SEGMENT_DISTANCE_M = 10000


@dataclass
class DataIntegrityReport:
    """Result of a data integrity check."""

    passed: bool = True
    station_coverage_ok: bool = True
    connection_integrity_ok: bool = True
    distance_accuracy_ok: bool = True
    issues: List[str] = field(default_factory=list)


def check_data_integrity(data: dict, network: Optional[SubwayNetwork] = None) -> DataIntegrityReport:
    """Run station coverage, connection integrity and distance accuracy checks."""
    if network is None:
        network = SubwayNetwork.from_data(data)

    coverage = _check_station_coverage(data, network)
    connections = _check_connection_integrity(data, network)
    distances = _check_distance_accuracy(data)

    report = DataIntegrityReport(
        station_coverage_ok=not coverage,
        connection_integrity_ok=not connections,
        distance_accuracy_ok=not distances,
        issues=coverage + connections + distances + list(network.load_warnings),
    )
    report.passed = (report.station_coverage_ok and report.connection_integrity_ok
                     and report.distance_accuracy_ok)
    return report


def _check_station_coverage(data: dict, network: SubwayNetwork) -> List[str]:
    issues: List[str] = []
    names = [s.get("name") for s in data.get("stations", []) if isinstance(s, dict)]
    if not names:
        issues.append("No stations found in the dataset")

    for name, count in Counter(names).items():
        if count > 1:
            issues.append(f"Duplicate station name '{name}' ({count} entries)")

    line_names = set(network.line_names())
    for required in REQUIRED_MAIN_LINES:
        if required not in line_names:
            issues.append(f"Main line '{required}' is not covered by the dataset")
            continue
        line = network.get_line(required)
        if line is None or len(line.station_sequence) < MIN_STATIONS_PER_LINE:
            issues.append(f"Main line '{required}' has too few stations")

    for name in network.station_names():
        if not network.lines_of(name):
            issues.append(f"Station '{name}' does not belong to any line")
    return issues


def _check_connection_integrity(data: dict, network: SubwayNetwork) -> List[str]:
    issues: List[str] = []
    valid = set(network.station_to_number)
    seen = set()
    for index, conn in enumerate(data.get("connections", [])):
        if not isinstance(conn, dict) or any(k not in conn for k in ("source", "dest", "line", "distance")):
            issues.append(f"Connection #{index} is missing required fields")
            continue
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        label = f"{src} - {dst} ({line})"
        if src not in valid:
            issues.append(f"Connection {label}: unknown station '{src}'")
        if dst not in valid:
            issues.append(f"Connection {label}: unknown station '{dst}'")
        if src == dst:
            issues.append(f"Connection {label}: self-loop")
        if src in valid and line not in network.lines_of(src):
            issues.append(f"Connection {label}: '{src}' is not served by {line}")
        if dst in valid and line not in network.lines_of(dst):
            issues.append(f"Connection {label}: '{dst}' is not served by {line}")
        key = (frozenset((src, dst)), line)
        if key in seen:
            issues.append(f"Duplicate connection {label}")
        seen.add(key)

    issues.extend(_check_connectivity(network))
    return issues


def _check_connectivity(network: SubwayNetwork) -> List[str]:
    graph = network.graph
    vertices = graph.vertices()
    if not vertices:
        return ["Network has no stations"]
    start = vertices[0]
    seen = {start}
    queue = deque([start])
    while queue:
        vertex = queue.popleft()
        for edge in graph.neighbors(vertex):
            other = edge.other(vertex)
            if other not in seen:
                seen.add(other)
                queue.append(other)
    missing = [network.get_name(v) for v in vertices if v not in seen]
    if missing:
        sample = ", ".join(missing[:5])
        return [f"Network is disconnected: {len(missing)} station(s) unreachable from "
                f"'{network.get_name(start)}', e.g. {sample}"]
    return []


def _check_distance_accuracy(data: dict) -> List[str]:
    issues: List[str] = []
    for index, conn in enumerate(data.get("connections", [])):
        if not isinstance(conn, dict):
            continue
        distance = conn.get("distance")
        label = f"Connection #{index} ({conn.get('source')} - {conn.get('dest')})"
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            issues.append(f"{label}: distance is not numeric")
        elif distance <= 0:
            issues.append(f"{label}: distance must be positive, got {distance}")
        elif distance < MIN_SEGMENT_DISTANCE_M or distance > MAX_SEGMENT_DISTANCE_M:
            issues.append(f"{label}: distance {distance} m is outside the plausible range "
                          f"[{MIN_SEGMENT_DISTANCE_M}, {MAX_SEGMENT_DISTANCE_M}] m")
    return issues


def format_report(report: DataIntegrityReport) -> str:
    """Render a ``DataIntegrityReport`` as human-readable text."""
    def status(ok: bool) -> str:
        return "OK" if ok else "FAILED"

    lines = [
        f"Data integrity check: {'PASSED' if report.passed else 'FAILED'}",
        f"  Station coverage    : {status(report.station_coverage_ok)}",
        f"  Connection integrity: {status(report.connection_integrity_ok)}",
        f"  Distance accuracy   : {status(report.distance_accuracy_ok)}",
    ]
    if report.issues:
        lines.append("Issues:")
        lines.extend(f"  - {issue}" for issue in report.issues)
    else:
        lines.append("No issues found.")
    return "\n".join(lines)
