"""Data integrity checks for the subway network.

Checks performed:
    * coverage of the main lines,
    * consistency of stations and connection relationships,
    * connectivity of the whole network,
    * accuracy (plausibility) of inter-station distances.
"""

from network import SubwayNetwork  # noqa: F401  (type reference for readers)

MAIN_LINES = (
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

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: Problems that make the data unreliable.
        warnings: Suspicious but non-fatal observations.
        stats: Summary counters.
    """

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.stats = {}

    @property
    def ok(self):
        """True if no errors were found."""
        return not self.errors


def check_data_integrity(network):
    """Run all integrity checks on a ``SubwayNetwork`` and return an ``IntegrityReport``."""
    report = IntegrityReport()
    _check_station_coverage(network, report)
    _check_stations(network, report)
    _check_connections(network, report)
    _check_connectivity(network, report)
    _check_distances(network, report)
    report.stats = {
        "stations": len(network.station_to_number),
        "connections": network.connection_count(),
        "lines": len(network.all_lines()),
        "transfer_stations": len(network.transfer_stations()),
        "graph_edges": network.graph.num_edges(),
    }
    return report


def _check_station_coverage(network, report):
    """Verify that representative main lines are present with stations."""
    available = set(network.all_lines())
    for line in MAIN_LINES:
        if line not in available:
            report.warnings.append(f"Main line '{line}' has no stations in the dataset")
            continue
        count = len(network.line_stations(line))
        if count < 2:
            report.warnings.append(f"Main line '{line}' has only {count} station(s)")


def _check_stations(network, report):
    """Verify station records."""
    for entry in network.invalid_entries:
        report.errors.append(f"Invalid dataset entry: {entry}")
    for name in network.undeclared_stations():
        report.errors.append(
            f"Station '{name}' is used by a connection but missing from the station list")
    for name in network.stations():
        if not network.get_lines(name):
            report.warnings.append(f"Station '{name}' has no line affiliation")


def _check_connections(network, report):
    """Verify connection relationships against station line data."""
    seen = set()
    for conn in network.connections:
        source = str(conn.get("source", ""))
        dest = str(conn.get("dest", ""))
        line = str(conn.get("line", ""))
        if not source or not dest:
            report.errors.append("A connection is missing its source or dest station")
            continue
        if source == dest:
            report.errors.append(f"Connection on '{line}' links station '{source}' to itself")
            continue
        if not line:
            report.errors.append(f"Connection {source} - {dest} has no line name")

        key = tuple(sorted((source, dest))) + (line,)
        if key in seen:
            report.warnings.append(f"Duplicate connection {source} - {dest} on '{line}'")
        seen.add(key)

        for name in (source, dest):
            if network.has_station(name) and line and line not in network.get_lines(name):
                report.warnings.append(
                    f"Station '{name}' is not listed on line '{line}' used by its connection")


def _check_connectivity(network, report):
    """Verify that every station can be reached from every other station."""
    vertices = network.graph.vertices()
    if not vertices:
        report.errors.append("The network contains no stations")
        return

    start = vertices[0]
    visited = {start}
    stack = [start]
    while stack:
        current = stack.pop()
        for edge in network.graph.adjacent(current):
            nxt = edge.other(current)
            if nxt not in visited:
                visited.add(nxt)
                stack.append(nxt)

    for vertex in vertices:
        if vertex not in visited:
            report.errors.append(
                f"Station '{network.name_of(vertex)}' is not connected to the network")


def _check_distances(network, report):
    """Verify that distances are plausible for inter-station segments."""
    for edge in network.graph.edges():
        if edge.distance < MIN_REASONABLE_DISTANCE_M or edge.distance > MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(
                f"Distance {edge.distance} m between '{network.name_of(edge.source)}' and "
                f"'{network.name_of(edge.dest)}' on '{edge.line}' is outside the expected range "
                f"({MIN_REASONABLE_DISTANCE_M}-{MAX_REASONABLE_DISTANCE_M} m)")


def format_integrity_report(report):
    """Return a console-friendly text version of an ``IntegrityReport``."""
    lines = ["Data integrity check", "-" * 40]
    for key, value in report.stats.items():
        lines.append(f"{key.replace('_', ' ').capitalize()}: {value}")
    lines.append("")
    lines.append(f"Errors: {len(report.errors)}")
    for message in report.errors:
        lines.append(f"  [ERROR] {message}")
    lines.append(f"Warnings: {len(report.warnings)}")
    for message in report.warnings:
        lines.append(f"  [WARN] {message}")
    lines.append("")
    lines.append("Result: PASSED" if report.ok else "Result: FAILED")
    return "\n".join(lines)
