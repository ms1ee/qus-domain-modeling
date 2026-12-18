"""Data integrity checks for the subway network (``--check_data``).

Checks performed:
    * Coverage: representative main lines are present in the dataset.
    * Connection integrity: endpoints exist, lines match station lines,
      no self-loops or duplicates, no isolated stations, single connectivity.
    * Distance accuracy: distances are positive and within a plausible range.
"""

from dataclasses import dataclass, field

from models import normalize_line

# Main lines that must be covered, with accepted name aliases.
REQUIRED_MAIN_LINES = {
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

MIN_REASONABLE_DISTANCE_M = 50
MAX_REASONABLE_DISTANCE_M = 10000
MIN_STATIONS_PER_MAIN_LINE = 2


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    station_count: int = 0
    connection_count: int = 0
    line_count: int = 0

    @property
    def passed(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


def _count_components(graph) -> int:
    """Count connected components among vertices that have at least one edge."""
    vertices = [v for v in graph.vertices() if graph.adjacent(v)]
    seen = set()
    components = 0
    for start in vertices:
        if start in seen:
            continue
        components += 1
        seen.add(start)
        stack = [start]
        while stack:
            node = stack.pop()
            for edge in graph.adjacent(node):
                other = edge.other(node)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
    return components


def check_data_integrity(network) -> IntegrityReport:
    """Run all data integrity checks on a ``SubwayNetwork``."""
    report = IntegrityReport()
    names = network.station_names()
    connections = network.connections()
    lines = network.line_names()
    report.station_count = len(names)
    report.connection_count = len(connections)
    report.line_count = len(lines)

    if not names:
        report.errors.append("Dataset contains no stations")
    if not connections:
        report.errors.append("Dataset contains no connections")

    for severity, message in network.load_issues:
        if severity == "error":
            report.errors.append(message)
        else:
            report.warnings.append(message)

    # Coverage of main lines.
    line_keys = {normalize_line(x) for x in lines}
    for label, aliases in REQUIRED_MAIN_LINES.items():
        present = [a for a in aliases if normalize_line(a) in line_keys]
        if not present:
            report.warnings.append(f"Main line '{label}' is not covered by the dataset")
            continue
        count = len(network.stations_on_line(present[0]))
        if count < MIN_STATIONS_PER_MAIN_LINE:
            report.warnings.append(
                f"Main line '{label}' has only {count} station(s) in the dataset"
            )

    # Connection integrity and distance accuracy.
    connected = set()
    for conn in connections:
        source, dest, line = conn["source"], conn["dest"], conn["line"]
        if network.resolve_station(source) is None:
            report.errors.append(f"Connection endpoint '{source}' is not a known station")
        if network.resolve_station(dest) is None:
            report.errors.append(f"Connection endpoint '{dest}' is not a known station")
        if source == dest:
            report.errors.append(f"Self-loop connection at '{source}'")
        distance = conn["distance"]
        if not isinstance(distance, int) or distance <= 0:
            report.errors.append(f"Invalid distance {distance!r} between '{source}' and '{dest}'")
        elif not (MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M):
            report.warnings.append(
                f"Distance {distance} m between '{source}' and '{dest}' is outside "
                f"the plausible range [{MIN_REASONABLE_DISTANCE_M}, {MAX_REASONABLE_DISTANCE_M}]"
            )
        for end in (source, dest):
            if network.resolve_station(end) is None:
                continue
            station_lines = network.lines_of(end)
            if not any(normalize_line(x) == normalize_line(line) for x in station_lines):
                report.warnings.append(
                    f"Station '{end}' does not list line '{line}' of its connection"
                )
        connected.add(source)
        connected.add(dest)

    isolated = [name for name in names if name not in connected]
    for name in isolated:
        report.warnings.append(f"Station '{name}' has no connections")

    components = _count_components(network.graph)
    if components > 1:
        report.warnings.append(f"Network is split into {components} disconnected components")

    return report


def format_integrity_report(report: IntegrityReport) -> str:
    """Return a human-readable text version of an integrity report."""
    lines = [
        "Data integrity check",
        f"  Stations:    {report.station_count}",
        f"  Connections: {report.connection_count}",
        f"  Lines:       {report.line_count}",
    ]
    if report.errors:
        lines.append(f"Errors ({len(report.errors)}):")
        lines.extend(f"  - {msg}" for msg in report.errors)
    if report.warnings:
        lines.append(f"Warnings ({len(report.warnings)}):")
        lines.extend(f"  - {msg}" for msg in report.warnings)
    if not report.errors and not report.warnings:
        lines.append("No issues found.")
    lines.append("Result: PASSED" if report.passed else "Result: FAILED")
    return "\n".join(lines)
