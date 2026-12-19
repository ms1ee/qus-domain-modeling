"""Data integrity checks for the subway network dataset."""

from dataclasses import dataclass, field
from typing import List

from models import normalize_line_name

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
MAX_REASONABLE_DISTANCE_METERS = 5000


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self):
        """Render the report as human-readable text."""
        lines = [f"Data integrity check: {'PASSED' if self.ok else 'FAILED'}"]
        lines.append(f"Errors: {len(self.errors)}, warnings: {len(self.warnings)}")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN]  {message}")
        return "\n".join(lines)


def _check_coverage(data, report):
    """Verify that main lines of the Beijing Subway are present."""
    present = set()
    for station in data.get("stations", []):
        for line in station.get("lines", []):
            present.add(normalize_line_name(line))
    for conn in data.get("connections", []):
        present.add(normalize_line_name(conn.get("line", "")))
    for required in REQUIRED_LINES:
        if normalize_line_name(required) not in present:
            report.warnings.append(f"main line '{required}' not found in dataset")
    if not data.get("stations"):
        report.errors.append("dataset contains no stations")


def _check_connections(data, network, report):
    """Verify references, distances and duplicates of connections."""
    station_lines = {}
    for station in data.get("stations", []):
        name = station.get("name")
        if not name:
            report.errors.append("station entry without a name")
            continue
        station_lines.setdefault(name, []).extend(station.get("lines", []))
    station_names = set(station_lines)

    seen = set()
    for index, conn in enumerate(data.get("connections", []), start=1):
        label = f"connection #{index}"
        missing = [k for k in ("source", "dest", "distance", "line") if k not in conn]
        if missing:
            report.errors.append(f"{label} is missing fields: {', '.join(missing)}")
            continue
        src, dst = conn["source"], conn["dest"]
        for end in (src, dst):
            if end not in station_names:
                report.errors.append(f"{label} references unknown station '{end}'")
        if src == dst:
            report.errors.append(f"{label} connects station '{src}' to itself")

        distance = conn["distance"]
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            report.errors.append(f"{label} has non-numeric distance {distance!r}")
        elif distance <= 0:
            report.errors.append(f"{label} ({src} - {dst}) has non-positive distance {distance}")
        elif distance > MAX_REASONABLE_DISTANCE_METERS:
            report.warnings.append(
                f"{label} ({src} - {dst}) has unusually long distance {distance} m"
            )

        key = (frozenset((src, dst)), normalize_line_name(conn["line"]))
        if key in seen:
            report.warnings.append(f"{label} duplicates an earlier connection ({src} - {dst})")
        seen.add(key)

        for end in (src, dst):
            if end in station_lines and conn["line"] not in station_lines[end]:
                report.warnings.append(
                    f"{label}: line '{conn['line']}' is not listed for station '{end}'"
                )

    graph = network.graph
    for node in graph.nodes():
        if not graph.adjacent(node):
            report.errors.append(
                f"station '{network.number_to_name.get(node, node)}' has no connections"
            )

    seen_nodes = set()
    components = 0
    for node in graph.nodes():
        if node in seen_nodes:
            continue
        components += 1
        seen_nodes.add(node)
        stack = [node]
        while stack:
            current = stack.pop()
            for edge in graph.adjacent(current):
                neighbour = edge.other_end(current)
                if neighbour not in seen_nodes:
                    seen_nodes.add(neighbour)
                    stack.append(neighbour)
    if components > 1:
        report.warnings.append(f"network is split into {components} disconnected components")

    for conn in network.invalid_connections:
        report.errors.append(f"connection {conn} could not be modelled in the graph")


def check_data_integrity(network):
    """Run all integrity checks on a SubwayNetwork and return an IntegrityReport."""
    report = IntegrityReport()
    data = network.data_snapshot()
    _check_coverage(data, report)
    _check_connections(data, network, report)
    return report
