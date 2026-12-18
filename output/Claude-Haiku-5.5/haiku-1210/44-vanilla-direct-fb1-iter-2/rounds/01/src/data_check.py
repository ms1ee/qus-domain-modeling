"""Data integrity checks for the subway network (triggered by --check_data)."""
from collections import deque

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range for distances between adjacent stations (meters).
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class CheckReport:
    """Collected results of an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def passed(self):
        return not self.errors


def _normalize(text):
    return "".join(str(text).split()).casefold()


def check_network(network):
    """Run all integrity checks on a SubwayNetwork and return a CheckReport."""
    report = CheckReport()
    graph = network.graph
    edges = graph.edges()

    # 1. Coverage of main lines.
    present = {_normalize(line) for line in network.line_names()}
    for line in MAIN_LINES:
        if _normalize(line) not in present:
            report.warnings.append(f"main line '{line}' is not represented in the dataset")
        else:
            count = len(network.stations_on_line(
                network.line_matches(line) or line))
            report.info.append(f"main line '{line}' covers {count} stations")
    report.info.append(
        f"dataset contains {len(network.station_to_number)} stations and {len(edges)} connections")

    # 2. Loading problems (invalid or conflicting records) are errors.
    for issue in network.build_issues:
        report.errors.append(f"connection data: {issue}")
    for name in sorted(network.unlisted_stations):
        report.warnings.append(
            f"station '{name}' is referenced by connections but missing from the station list")

    # 3. Connection integrity: bidirectional adjacency and line consistency.
    for edge in edges:
        for vertex in (edge.source, edge.dest):
            if not any(e is edge for e in graph.adj(vertex)):
                report.errors.append(f"edge {edge!r} is missing from adjacency of {vertex}")
        for vertex in (edge.source, edge.dest):
            name = network.name_of(vertex)
            if edge.line not in graph.get_station_lines(name):
                report.warnings.append(
                    f"station '{name}' is not listed on line '{edge.line}' of one of its connections")

    isolated = [network.name_of(v) for v in graph.vertices() if not graph.adj(v)]
    for name in sorted(isolated):
        report.warnings.append(f"station '{name}' has no connections")

    # Connectivity: count connected components.
    seen = set()
    components = 0
    for vertex in graph.vertices():
        if vertex in seen:
            continue
        components += 1
        queue = deque([vertex])
        seen.add(vertex)
        while queue:
            current = queue.popleft()
            for edge in graph.adj(current):
                nxt = edge.other(current)
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
    if components > 1:
        report.warnings.append(f"network is split into {components} disconnected components")

    # 4. Distance accuracy.
    for edge in edges:
        if not isinstance(edge.distance, int) or edge.distance <= 0:
            report.errors.append(f"invalid distance {edge.distance!r} on {edge.line}")
        elif not (MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M):
            report.warnings.append(
                f"distance {edge.distance} m between {network.name_of(edge.source)} and "
                f"{network.name_of(edge.dest)} on {edge.line} is outside the expected range")

    return report


def run_data_check(network, output=print):
    """Run the integrity check, print a summary and return True if no errors were found."""
    report = check_network(network)
    output("Data integrity check")
    output("-" * 60)
    for message in report.info:
        output(f"[INFO]    {message}")
    for message in report.warnings:
        output(f"[WARNING] {message}")
    for message in report.errors:
        output(f"[ERROR]   {message}")
    output("-" * 60)
    output(f"Result: {'PASSED' if report.passed else 'FAILED'} "
           f"({len(report.errors)} errors, {len(report.warnings)} warnings)")
    return report.passed
