"""Data integrity checks for the subway network (triggered by --check_data)."""

from dataclasses import dataclass, field

# Main lines that must be represented in the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances above this threshold between adjacent stations are reported as suspicious.
MAX_PLAUSIBLE_DISTANCE_M = 5000


@dataclass
class IntegrityReport:
    """Result of an integrity check.

    Attributes:
        errors: problems that make the data unusable.
        warnings: suspicious or incomplete data.
        stats: summary counts.
    """

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def passed(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


def check_data_integrity(network):
    """Run coverage, connection and distance checks on a SubwayNetwork.

    Returns:
        IntegrityReport with errors, warnings and statistics.
    """
    report = IntegrityReport()
    names = network.station_names()
    lines = network.all_lines()
    connections = network.connections
    report.stats = {
        "stations": len(names),
        "lines": len(lines),
        "connections": len(connections),
        "transfer_stations": len(network.transfer_stations()),
    }

    # 1. Station data coverage.
    for line in REQUIRED_MAIN_LINES:
        if line not in lines:
            report.warnings.append(f"main line '{line}' is not covered by the dataset")
    for line in lines:
        if len(network.line_stations(line)) < 2:
            report.warnings.append(f"line '{line}' has fewer than two stations")

    # 2. Connection integrity.
    for message in network.invalid_connections:
        report.errors.append(message)

    seen_pairs = set()
    for conn in connections:
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        if src not in names or dst not in names:
            report.errors.append(f"connection {src} -> {dst} references an unknown station")
            continue
        key = (min(src, dst), max(src, dst), line)
        if key in seen_pairs:
            report.warnings.append(f"duplicate connection {src} - {dst} on {line}")
        seen_pairs.add(key)
        for station in (src, dst):
            if line and line not in network.get_station_lines(station):
                report.warnings.append(
                    f"station '{station}' is not listed as serving line '{line}'"
                )
        # 3. Distance accuracy.
        distance = conn["distance"]
        if isinstance(distance, (int, float)) and distance > MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(
                f"distance {src} - {dst} ({line}) = {distance} m looks implausibly large"
            )

    graph = network.graph
    for vertex, edges in graph.adj.items():
        for edge in edges:
            other = edge.other(vertex)
            if not any(back is edge for back in graph.adjacent(other)):
                report.errors.append(
                    f"adjacency asymmetry between stations {vertex} and {other}"
                )

    for name in names:
        number = network.get_station_number(name)
        if not graph.adjacent(number):
            report.warnings.append(f"station '{name}' has no connections")

    # Connectivity: every station should be reachable from the first one.
    if names:
        start = network.get_station_number(names[0])
        visited = {start}
        stack = [start]
        while stack:
            current = stack.pop()
            for edge in graph.adjacent(current):
                nxt = edge.other(current)
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        unreachable = [n for n in names if network.get_station_number(n) not in visited]
        if unreachable:
            report.warnings.append(
                f"{len(unreachable)} station(s) are not connected to the main network"
            )
    return report


def format_integrity_report(report):
    """Render an IntegrityReport as human-readable text."""
    out = ["Data integrity check", "=" * 40]
    for key, value in report.stats.items():
        out.append(f"{key.replace('_', ' ').capitalize():<20}: {value}")
    out.append("")
    out.append(f"Errors ({len(report.errors)}):")
    out.extend(f"  - {msg}" for msg in report.errors) if report.errors else out.append("  (none)")
    out.append(f"Warnings ({len(report.warnings)}):")
    out.extend(f"  - {msg}" for msg in report.warnings) if report.warnings else out.append("  (none)")
    out.append("")
    out.append("Result: PASSED" if report.passed else "Result: FAILED")
    return "\n".join(out)
