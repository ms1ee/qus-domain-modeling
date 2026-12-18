"""Data integrity checks for the subway network (used by --check_data)."""

from subway_network import REQUIRED_MAIN_LINES

MIN_STATIONS_PER_MAIN_LINE = 3
MIN_SEGMENT_DISTANCE_M = 100
MAX_SEGMENT_DISTANCE_M = 5000


class IntegrityReport:
    """Collects errors, warnings and summary lines of an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.summary_lines = []

    @property
    def passed(self) -> bool:
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def add_error(self, message):
        self.errors.append(message)

    def add_warning(self, message):
        self.warnings.append(message)

    def to_text(self) -> str:
        """Render the report as human-readable text."""
        out = ["Data integrity check report", "=" * 40]
        out.extend(self.summary_lines)
        out.append(f"Errors: {len(self.errors)}, Warnings: {len(self.warnings)}")
        out.extend(f"[ERROR] {message}" for message in self.errors)
        out.extend(f"[WARNING] {message}" for message in self.warnings)
        out.append("Result: PASSED" if self.passed else "Result: FAILED")
        return "\n".join(out)


def run_integrity_check(network) -> IntegrityReport:
    """Run coverage, connection and distance checks on a SubwayNetwork."""
    report = IntegrityReport()
    report.summary_lines.append(f"Stations: {len(network.station_names())}")
    report.summary_lines.append(f"Connections: {len(network.connections())}")
    report.summary_lines.append(f"Lines: {len(network.line_names())}")

    _check_coverage(network, report)
    _check_connection_integrity(network, report)
    _check_distance_accuracy(network, report)
    return report


def _check_coverage(network, report):
    """Verify that every required main line is present with enough stations."""
    if not network.station_names():
        report.add_error("the network contains no stations")
        return
    for canonical in REQUIRED_MAIN_LINES:
        actual = network.find_line(canonical)
        if actual is None:
            report.add_error(f"main line '{canonical}' is missing from the network data")
            continue
        count = len(network.stations_on_line(actual))
        if count < MIN_STATIONS_PER_MAIN_LINE:
            report.add_error(f"main line '{actual}' has only {count} station(s)")


def _check_connection_integrity(network, report):
    """Check references, self-loops, duplicates, declared lines and connectivity."""
    stations = set(network.station_names())
    for name in network.undeclared_stations:
        report.add_warning(f"station '{name}' appears in connections but not in the stations list")

    connections = network.connections()
    seen = set()
    used_lines = set()
    for index, record in enumerate(connections, 1):
        source, dest, line = record["source"], record["dest"], record["line"]
        label = f"connection #{index} ({source} - {dest}, {line})"
        used_lines.add(line)

        if source not in stations or dest not in stations:
            report.add_error(f"{label} references an unknown station")
        if source == dest:
            report.add_error(f"{label} is a self-loop")

        key = (frozenset((source, dest)), line)
        if key in seen:
            report.add_warning(f"{label} is duplicated")
        seen.add(key)

        for name in (source, dest):
            if line not in network.declared_lines(name):
                report.add_warning(f"station '{name}' does not declare line '{line}'")

    for name in network.station_names():
        for line in network.declared_lines(name):
            if line not in used_lines:
                report.add_warning(f"line '{line}' declared at '{name}' has no connections")

    _check_connectivity(network, report)


def _check_connectivity(network, report):
    """Report isolated stations and stations unreachable from the first station."""
    graph = network.graph
    vertices = graph.vertices()
    if not vertices:
        return

    isolated = [network.get_name(v) for v in vertices if not graph.adj(v)]
    if isolated:
        report.add_warning(f"{len(isolated)} isolated station(s): {', '.join(isolated[:5])}")

    start = vertices[0]
    seen = {start}
    stack = [start]
    while stack:
        vertex = stack.pop()
        for edge in graph.adj(vertex):
            neighbour = edge.other(vertex)
            if neighbour not in seen:
                seen.add(neighbour)
                stack.append(neighbour)

    unreachable = [network.get_name(v) for v in vertices if v not in seen]
    if unreachable:
        report.add_warning(
            f"{len(unreachable)} station(s) not connected to '{network.get_name(start)}': "
            f"{', '.join(unreachable[:5])}")


def _check_distance_accuracy(network, report):
    """Verify that every segment distance is a plausible positive integer in meters."""
    for index, record in enumerate(network.connections(), 1):
        distance = record["distance"]
        label = f"connection #{index} ({record['source']} - {record['dest']}, {record['line']})"
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            report.add_error(f"{label} has a non-numeric distance {distance!r}")
        elif distance <= 0:
            report.add_error(f"{label} has a non-positive distance {distance}")
        elif isinstance(distance, float) and not distance.is_integer():
            report.add_warning(f"{label} distance {distance} is not an integer number of meters")
        elif not (MIN_SEGMENT_DISTANCE_M <= distance <= MAX_SEGMENT_DISTANCE_M):
            report.add_warning(f"{label} distance {distance} m is outside the usual range "
                               f"({MIN_SEGMENT_DISTANCE_M}-{MAX_SEGMENT_DISTANCE_M} m)")
