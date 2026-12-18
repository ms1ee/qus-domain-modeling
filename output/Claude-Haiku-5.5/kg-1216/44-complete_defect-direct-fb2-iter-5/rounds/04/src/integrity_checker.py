"""Data integrity checks for the subway dataset (triggered by --check_data)."""

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple

from subway_network import SubwayNetwork

# Main lines that must be represented in the dataset.
REQUIRED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_STATIONS_PER_MAIN_LINE = 2
MIN_REASONABLE_DISTANCE_M = 50
MAX_REASONABLE_DISTANCE_M = 5000


@dataclass
class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: Problems that make the data unusable for some queries.
        warnings: Suspicious data that should be reviewed.
    """

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self) -> str:
        """Return a human readable report."""
        lines = ["Data integrity check"]
        lines.append("Result: " + ("PASSED" if self.ok else "FAILED"))
        lines.append(f"Errors: {len(self.errors)}")
        for msg in self.errors:
            lines.append(f"  [ERROR] {msg}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for msg in self.warnings:
            lines.append(f"  [WARN] {msg}")
        return "\n".join(lines)


def check_data(data: Dict[str, Any]) -> IntegrityReport:
    """Run all integrity checks on a subway dataset.

    Checks performed:
        * Coverage of the required main lines.
        * Station data quality (lines present, names normalized).
        * Connection integrity (known stations, consistent lines, no duplicates).
        * Network connectivity (isolated stations, disconnected components).
        * Distance accuracy (positive, within a plausible range).

    Args:
        data: Raw dataset dictionary.

    Returns:
        An IntegrityReport.
    """
    report = IntegrityReport()
    try:
        network = SubwayNetwork(data)
    except ValueError as exc:
        report.errors.append(f"Data structure invalid: {exc}")
        return report

    _check_coverage(network, report)
    _check_stations(data, network, report)
    _check_connections(data, report)
    _check_connectivity(network, report)
    _check_distances(data, report)
    return report


def _check_coverage(network: SubwayNetwork, report: IntegrityReport) -> None:
    """Verify that representative stations of each main line are included."""
    for line in REQUIRED_MAIN_LINES:
        count = len(network.stations_on_line(line))
        if count == 0:
            report.errors.append(f"Main line '{line}' is missing from the dataset")
        elif count < MIN_STATIONS_PER_MAIN_LINE:
            report.warnings.append(
                f"Main line '{line}' has only {count} station(s)")


def _check_stations(data: Dict[str, Any], network: SubwayNetwork, report: IntegrityReport) -> None:
    """Check station entries for naming and line affiliation problems."""
    seen: Set[str] = set()
    for station in data["stations"]:
        name = station["name"]
        if name != name.strip():
            report.warnings.append(f"Station name '{name}' has leading/trailing spaces")
        if name in seen:
            report.warnings.append(f"Station '{name}' is listed more than once")
        seen.add(name)
        if not station.get("lines"):
            report.warnings.append(f"Station '{name}' has no line affiliation")


def _check_connections(data: Dict[str, Any], report: IntegrityReport) -> None:
    """Check that connections reference known stations and consistent lines."""
    raw_lines: Dict[str, Set[str]] = {}
    for station in data["stations"]:
        raw_lines.setdefault(station["name"], set()).update(station.get("lines", []))

    seen_pairs: Set[Tuple[frozenset, str]] = set()
    for index, conn in enumerate(data["connections"]):
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        label = f"Connection #{index} ({src} - {dst}, {line})"
        if src not in raw_lines or dst not in raw_lines:
            unknown = [n for n in (src, dst) if n not in raw_lines]
            report.errors.append(f"{label} references unknown station(s): {', '.join(unknown)}")
            continue
        if src == dst:
            report.errors.append(f"{label} connects a station to itself")
        for name in (src, dst):
            if line not in raw_lines[name]:
                report.errors.append(f"{label}: station '{name}' is not listed on line '{line}'")
        key = (frozenset((src, dst)), line)
        if key in seen_pairs:
            report.warnings.append(f"{label} is a duplicate connection")
        seen_pairs.add(key)


def _check_connectivity(network: SubwayNetwork, report: IntegrityReport) -> None:
    """Detect isolated stations and disconnected components of the graph."""
    graph = network.graph
    for number in graph.vertices():
        if not graph.adj(number):
            report.errors.append(f"Station '{network.get_station_name(number)}' has no connections")

    visited: Set[int] = set()
    components: List[List[str]] = []
    for start in graph.vertices():
        if start in visited:
            continue
        component: List[str] = []
        queue = deque([start])
        visited.add(start)
        while queue:
            v = queue.popleft()
            component.append(network.get_station_name(v))
            for edge in graph.adj(v):
                w = edge.other(v)
                if w not in visited:
                    visited.add(w)
                    queue.append(w)
        components.append(component)

    if len(components) > 1:
        report.warnings.append(
            f"Network is split into {len(components)} disconnected components")


def _check_distances(data: Dict[str, Any], report: IntegrityReport) -> None:
    """Check that distances are positive and within a plausible range."""
    for index, conn in enumerate(data["connections"]):
        distance = conn["distance"]
        label = f"Connection #{index} ({conn['source']} - {conn['dest']}, {conn['line']})"
        if distance <= 0:
            report.errors.append(f"{label} has non-positive distance {distance}")
        elif distance > MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(f"{label} has an unusually large distance {distance} m")
        elif distance < MIN_REASONABLE_DISTANCE_M:
            report.warnings.append(f"{label} has an unusually small distance {distance} m")
