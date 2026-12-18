"""
Data integrity checks for the subway network (triggered by --check_data).

Checks performed:
  * station coverage: main lines exist and stations have lines,
  * connection check: endpoints exist, edge lines are served by both stations,
    dataset loading issues, and overall network connectivity,
  * distance check: every distance is positive and plausible.
"""

from collections import deque
from dataclasses import dataclass, field

REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_STATIONS_PER_MAIN_LINE = 2
MAX_REASONABLE_DISTANCE_METERS = 10000.0


@dataclass
class IntegrityReport:
    """Outcome of a data integrity check."""
    passed: bool
    station_coverage_ok: bool
    connection_check_ok: bool
    distance_check_ok: bool
    issues: list = field(default_factory=list)


def check_integrity(network):
    """
    Run all integrity checks against a SubwayNetwork.

    Returns:
        IntegrityReport: Results and a list of human-readable issues.
    """
    issues = []

    # Station coverage
    coverage_ok = True
    if not network.station_to_number:
        issues.append("No stations loaded")
        coverage_ok = False
    for line_name in REQUIRED_MAIN_LINES:
        if not network.has_line(line_name):
            issues.append(f"Main line '{line_name}' is missing")
            coverage_ok = False
        elif len(network.lines[line_name].station_sequence) < MIN_STATIONS_PER_MAIN_LINE:
            issues.append(f"Main line '{line_name}' has too few stations")
            coverage_ok = False
    for name in network.station_names():
        if not network.station_lines(name):
            issues.append(f"Station '{name}' is not served by any line")
            coverage_ok = False

    # Connection relationships
    connection_ok = True
    for problem in network.build_issues:
        issues.append(f"Dataset problem: {problem}")
        connection_ok = False
    for edge in network.graph.edges():
        source_name = network.get_station_name(edge.source)
        dest_name = network.get_station_name(edge.dest)
        for name in (source_name, dest_name):
            if edge.line not in network.station_lines(name):
                issues.append(f"Connection {source_name} - {dest_name} uses line "
                              f"'{edge.line}', which does not serve '{name}'")
                connection_ok = False
    nodes = list(network.graph.adjacency_list)
    if nodes:
        seen = {nodes[0]}
        queue = deque([nodes[0]])
        while queue:
            node = queue.popleft()
            for edge in network.graph.neighbors(node):
                other = edge.other(node)
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        for node in nodes:
            if node not in seen:
                issues.append(f"Station '{network.get_station_name(node)}' is disconnected from the network")
                connection_ok = False

    # Distance accuracy
    distance_ok = True
    for edge in network.graph.edges():
        if not (0 < edge.distance <= MAX_REASONABLE_DISTANCE_METERS):
            issues.append(f"Distance {edge.distance} m between "
                          f"'{network.get_station_name(edge.source)}' and "
                          f"'{network.get_station_name(edge.dest)}' is out of range")
            distance_ok = False

    passed = coverage_ok and connection_ok and distance_ok
    return IntegrityReport(passed, coverage_ok, connection_ok, distance_ok, issues)


def format_integrity_report(report):
    """Render an IntegrityReport as console text."""
    def status(flag):
        return "OK" if flag else "FAILED"

    lines = [
        "Data integrity check: " + ("PASSED" if report.passed else "FAILED"),
        f"  Station coverage:   {status(report.station_coverage_ok)}",
        f"  Connection check:   {status(report.connection_check_ok)}",
        f"  Distance check:     {status(report.distance_check_ok)}",
    ]
    if report.issues:
        lines.append("Issues:")
        lines.extend(f"  - {issue}" for issue in report.issues)
    else:
        lines.append("No issues found.")
    return "\n".join(lines)
