"""Data integrity checks for the subway network (triggered by --check_data)."""

from collections import deque

from network import _line_key

# Representative main lines expected to be present in the dataset.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range for distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 200
MAX_PLAUSIBLE_DISTANCE_M = 5000


class CheckReport:
    """Collects errors and warnings produced by an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, message):
        self.errors.append(message)

    def warn(self, message):
        self.warnings.append(message)

    @property
    def ok(self):
        return not self.errors


def _count_components(network):
    """Return the number of connected components in the network graph."""
    graph = network.graph
    seen = set()
    components = 0
    for start in graph.vertices():
        if start in seen:
            continue
        components += 1
        queue = deque([start])
        seen.add(start)
        while queue:
            node = queue.popleft()
            for edge in graph.adj(node):
                nxt = edge.other(node)
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
    return components


def run_integrity_check(network):
    """Run coverage, connection and distance checks on the network.

    Returns:
        CheckReport: Errors (blocking problems) and warnings (suspicious data).
    """
    report = CheckReport()
    graph = network.graph

    # 1. Station data coverage: representative main lines.
    if not network.station_names():
        report.error("No stations found in the dataset")
    known = {_line_key(line): line for line in network.line_names()}
    for required in REQUIRED_LINES:
        key = _line_key(required)
        if key not in known:
            report.warn(f"Main line '{required}' is not covered by the dataset")
        elif len(network.stations_on_line(known[key])) < 2:
            report.error(f"Main line '{required}' has fewer than two stations")

    # 2. Station data: line affiliation and connectivity.
    for name in network.station_names():
        if not network.lines_of(name):
            report.error(f"Station '{name}' has no line affiliation")
        if not graph.adj(network.number_of(name)):
            report.warn(f"Station '{name}' has no connections")

    # 3. Connection integrity and distance accuracy.
    seen = set()
    for edge in graph.edges():
        a = network.name_of(edge.source)
        b = network.name_of(edge.dest)
        for station in (a, b):
            if edge.line not in network.lines_of(station):
                report.error(
                    f"Connection {a} - {b} is on '{edge.line}' but station "
                    f"'{station}' is not registered on that line"
                )
        if edge.distance <= 0:
            report.error(f"Connection {a} - {b} on '{edge.line}' has non-positive distance")
        elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
            report.warn(
                f"Connection {a} - {b} on '{edge.line}' has distance {edge.distance} m "
                f"outside the plausible range"
            )
        key = (min(a, b), max(a, b), edge.line)
        if key in seen:
            report.warn(f"Duplicate connection {a} - {b} on '{edge.line}'")
        seen.add(key)

    # 4. Network connectivity.
    components = _count_components(network)
    if components > 1:
        report.warn(f"Network is split into {components} disconnected components")

    return report


def format_check_report(report):
    """Render a CheckReport as text."""
    lines = ["Data integrity check"]
    lines.append(f"Errors: {len(report.errors)}")
    for message in report.errors:
        lines.append(f"  [ERROR] {message}")
    lines.append(f"Warnings: {len(report.warnings)}")
    for message in report.warnings:
        lines.append(f"  [WARN] {message}")
    lines.append("Result: PASSED" if report.ok else "Result: FAILED")
    return "\n".join(lines)
