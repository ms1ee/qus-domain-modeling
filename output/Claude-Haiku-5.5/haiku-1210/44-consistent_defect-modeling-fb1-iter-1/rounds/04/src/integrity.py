"""
Data integrity checks for the subway network.

Checks cover station/line coverage, connection consistency (connectivity,
reverse directions) and distance sanity. Results are collected in an
``IntegrityReport``.
"""

from collections import deque

# Main lines that must be represented in the network.
REQUIRED_MAIN_LINES = (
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

# Plausible distance range (meters) between adjacent stations.
MIN_REASONABLE_DISTANCE_M = 50.0
MAX_REASONABLE_DISTANCE_M = 10000.0


class IntegrityReport:
    """Collects errors and warnings found by integrity checks."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def ok(self):
        """True when no errors were recorded (warnings are allowed)."""
        return not self.errors

    def error(self, message):
        self.errors.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def format(self):
        """Return a human-readable text report."""
        lines = ["Data integrity check report", "-" * 40]
        if not self.errors and not self.warnings:
            lines.append("No issues found.")
        for message in self.errors:
            lines.append(f"[ERROR] {message}")
        for message in self.warnings:
            lines.append(f"[WARNING] {message}")
        lines.append("-" * 40)
        lines.append(f"Result: {'PASSED' if self.ok else 'FAILED'} "
                     f"({len(self.errors)} error(s), {len(self.warnings)} warning(s))")
        return "\n".join(lines)


def check_station_coverage(network, report):
    """Verify that stations exist and that the main lines are covered."""
    if network.station_count == 0:
        report.error("The network contains no stations")
        return

    available = set(network.all_lines())
    for line in REQUIRED_MAIN_LINES:
        if line not in available:
            report.warning(f"Main line '{line}' is not present in the network")
        elif len(network.stations_on_line(line)) < 2:
            report.warning(f"Main line '{line}' has fewer than two stations")


def check_connection_integrity(network, report):
    """Verify connectivity and the consistency of connection directions."""
    graph = network.graph
    if graph.num_nodes == 0:
        return

    # Stations without any connection.
    connected = set()
    for edge in graph.edges():
        connected.add(edge.source)
        connected.add(edge.dest)
    isolated = [n for n in graph.nodes() if n not in connected]
    for number in isolated:
        report.warning(f"Station '{network.name_of(number)}' has no connections")

    # Connections lacking a reverse direction (aggregated).
    pairs = {(e.source, e.dest) for e in graph.edges()}
    one_way = [(a, b) for (a, b) in pairs if (b, a) not in pairs]
    if one_way:
        report.warning(f"{len(one_way)} connection direction(s) have no reverse direction")

    # Connectivity of the undirected view of the network.
    undirected = {n: set() for n in graph.nodes()}
    for edge in graph.edges():
        undirected[edge.source].add(edge.dest)
        undirected[edge.dest].add(edge.source)

    seen = set()
    components = 0
    for start in undirected:
        if start in seen:
            continue
        components += 1
        queue = deque([start])
        seen.add(start)
        while queue:
            node = queue.popleft()
            for neighbour in undirected[node]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
    if components > 1:
        report.error(f"The network is disconnected: found {components} separate components")


def check_distance_accuracy(network, report):
    """Verify that distances are positive, plausible and consistent."""
    graph = network.graph

    non_positive = []
    out_of_range = []
    seen_keys = {}
    distances = {}

    for edge in graph.edges():
        name = f"{network.name_of(edge.source)} -> {network.name_of(edge.dest)} ({edge.line})"
        if edge.distance <= 0:
            non_positive.append(name)
        elif not (MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M):
            out_of_range.append(f"{name}: {edge.distance} m")

        key = (edge.source, edge.dest, edge.line)
        seen_keys[key] = seen_keys.get(key, 0) + 1
        distances[(edge.source, edge.dest, edge.line)] = edge.distance

    if non_positive:
        report.error(f"{len(non_positive)} connection(s) have non-positive distance, e.g. {non_positive[0]}")
    for item in out_of_range[:10]:
        report.warning(f"Unusual distance: {item}")
    if len(out_of_range) > 10:
        report.warning(f"{len(out_of_range) - 10} more connection(s) have unusual distances")

    duplicates = [k for k, count in seen_keys.items() if count > 1]
    if duplicates:
        report.warning(f"{len(duplicates)} duplicate connection(s) found")

    mismatched = 0
    for (a, b, line), dist in distances.items():
        reverse = distances.get((b, a, line))
        if reverse is not None and reverse != dist:
            mismatched += 1
    if mismatched:
        report.warning(f"{mismatched} connection pair(s) have different distances in each direction")


def run_integrity_check(network):
    """Run all integrity checks and return an ``IntegrityReport``."""
    report = IntegrityReport()
    check_station_coverage(network, report)
    check_connection_integrity(network, report)
    check_distance_accuracy(network, report)
    return report
