"""Data integrity checks for the subway network (used by --check_data)."""

from collections import defaultdict

# Main lines that must be represented in the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
# Plausible distance range between adjacent stations (meters).
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class IntegrityReport:
    """Collects the outcome of an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def passed(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self):
        """Return a human-readable text report."""
        out = ["Subway data integrity check", "-" * 40]
        out.extend(f"[INFO] {m}" for m in self.info)
        out.extend(f"[WARN] {m}" for m in self.warnings)
        out.extend(f"[ERROR] {m}" for m in self.errors)
        status = "PASSED" if self.passed else "FAILED"
        out.append(
            f"Result: {status} ({len(self.errors)} error(s), {len(self.warnings)} warning(s))"
        )
        return "\n".join(out)


def check_network_integrity(network):
    """Run all data integrity checks on a SubwayNetwork.

    Returns:
        IntegrityReport
    """
    report = IntegrityReport()
    _check_station_coverage(network, report)
    _check_connection_integrity(network, report)
    _check_distance_accuracy(network, report)
    report.info.append(
        f"Stations: {len(network.all_stations())}, "
        f"directed connections: {network.graph.num_edges}, "
        f"lines: {len(network.all_lines())}"
    )
    return report


def _check_station_coverage(network, report):
    """Verify that representative main lines and stations are present."""
    if not network.all_stations():
        report.errors.append("The dataset contains no stations")
        return
    covered = set(network.all_lines())
    for line in REQUIRED_MAIN_LINES:
        if line not in covered:
            report.warnings.append(f"Main line '{line}' is not covered by the dataset")
        elif len(network.line_stations.get(line, [])) < 2:
            report.warnings.append(f"Main line '{line}' has fewer than 2 stations")
    for name in network.all_stations():
        if not network.lines_of(name):
            report.warnings.append(f"Station '{name}' is not assigned to any line")


def _check_connection_integrity(network, report):
    """Verify connection endpoints, reverse connections and line membership."""
    graph = network.graph
    distances = {}
    incident = defaultdict(set)
    total = 0

    for edge in graph.edges():
        total += 1
        src_name = network.name_of(edge.source) if graph.has_vertex(edge.source) else str(edge.source)
        dst_name = network.name_of(edge.dest) if graph.has_vertex(edge.dest) else str(edge.dest)
        if not graph.has_vertex(edge.source) or not graph.has_vertex(edge.dest):
            report.errors.append(f"Connection references unknown station numbers: {edge}")
            continue
        if edge.source == edge.dest:
            report.errors.append(f"Connection on line '{edge.line}' starts and ends at '{src_name}'")
        key = (edge.source, edge.dest, edge.line)
        if key in distances and distances[key] != edge.distance:
            report.warnings.append(
                f"Duplicate connection {src_name} -> {dst_name} ({edge.line}) with different distances"
            )
        distances.setdefault(key, edge.distance)
        incident[edge.source].add(edge.line)
        incident[edge.dest].add(edge.line)

    one_way = 0
    for (src, dst, line), dist in distances.items():
        reverse = distances.get((dst, src, line))
        if reverse is None:
            one_way += 1
        elif reverse != dist:
            report.warnings.append(
                f"Distance mismatch between {network.name_of(src)} and {network.name_of(dst)} "
                f"on {line}: {dist} m vs {reverse} m"
            )
    if one_way:
        report.warnings.append(
            f"{one_way} connection(s) have no reverse direction on the same line"
        )

    for name in network.all_stations():
        number = network.number_of(name)
        if number not in incident:
            report.warnings.append(f"Station '{name}' has no connections")
            continue
        missing = set(network.lines_of(name)) - incident[number]
        for line in sorted(missing):
            report.warnings.append(f"Station '{name}' lists line '{line}' but has no such connection")

    report.info.append(f"Checked {total} directed connection(s)")


def _check_distance_accuracy(network, report):
    """Verify that distances are positive and within a plausible range."""
    for edge in network.graph.edges():
        label = f"{network.name_of(edge.source)} -> {network.name_of(edge.dest)} ({edge.line})"
        if not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
            report.errors.append(f"Invalid distance {edge.distance!r} for {label}")
        elif edge.distance < MIN_REASONABLE_DISTANCE_M:
            report.warnings.append(f"Suspiciously short distance {edge.distance} m for {label}")
        elif edge.distance > MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(f"Suspiciously long distance {edge.distance} m for {label}")
