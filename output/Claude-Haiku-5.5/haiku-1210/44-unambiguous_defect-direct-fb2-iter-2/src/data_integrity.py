"""Data integrity checks for the subway network (used by --check_data)."""

from collections import Counter, deque

from network import parse_distance

# Main lines that should be represented in the dataset.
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

MIN_REASONABLE_DISTANCE_M = 200
MAX_REASONABLE_DISTANCE_M = 5000


class IntegrityReport:
    """Collects informational messages, warnings and errors of a check."""

    def __init__(self):
        self.info_messages = []
        self.warnings = []
        self.errors = []

    @property
    def is_ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def add_info(self, message):
        self.info_messages.append(message)

    def add_warning(self, message):
        self.warnings.append(message)

    def add_error(self, message):
        self.errors.append(message)

    def format(self):
        """Return the report as multi-line text."""
        lines = ["Beijing Subway data integrity check", "-" * 40]
        lines.extend(f"[INFO]    {m}" for m in self.info_messages)
        lines.extend(f"[WARNING] {m}" for m in self.warnings)
        lines.extend(f"[ERROR]   {m}" for m in self.errors)
        status = "PASSED" if self.is_ok else "FAILED"
        lines.append("-" * 40)
        lines.append(
            f"Result: {status} ({len(self.errors)} errors, {len(self.warnings)} warnings)"
        )
        return "\n".join(lines)


def check_data_integrity(network):
    """Run all integrity checks on a SubwayNetwork and return an IntegrityReport."""
    report = IntegrityReport()
    _check_station_coverage(network, report)
    _check_connection_integrity(network, report)
    _check_distance_accuracy(network, report)
    _check_connectivity(network, report)
    return report


def _check_station_coverage(network, report):
    stations = network.station_names()
    lines = network.line_names()
    if not stations:
        report.add_error("No stations are loaded")
        return
    report.add_info(
        f"Stations: {len(stations)}, lines: {len(lines)}, "
        f"connections: {len(network.connections())}"
    )

    lowered = {line.casefold() for line in lines}
    for required in REQUIRED_MAIN_LINES:
        if required.casefold() not in lowered:
            report.add_warning(f"Main line '{required}' is not covered by the station data")

    counts = Counter(conn["line"] for conn in network.connections())
    for line in lines:
        if counts.get(line, 0) == 0:
            report.add_warning(f"Line '{line}' has no connection data")


def _check_connection_integrity(network, report):
    stations = set(network.station_names())

    for name in network.missing_station_refs:
        report.add_error(f"Connection references station '{name}' that is not listed in stations")
    for reason in network.skipped_connections:
        report.add_error(f"Connection skipped: {reason}")

    seen = Counter()
    connected = set()
    for conn in network.connections():
        source, dest, line = conn["source"], conn["dest"], conn["line"]
        if not source or not dest:
            report.add_error("Connection with an empty station name")
            continue
        if source == dest:
            report.add_error(f"Self-loop connection at station '{source}' ({line})")
            continue
        if source not in stations or dest not in stations:
            report.add_error(f"Connection '{source}' - '{dest}' references unknown station")
            continue
        connected.update((source, dest))
        seen[(frozenset((source, dest)), line)] += 1
        for station in (source, dest):
            if line and line not in network.lines_of(station):
                report.add_warning(
                    f"Station '{station}' is not listed as serving line '{line}'"
                )

    for (pair, line), count in seen.items():
        if count > 1:
            names = " - ".join(sorted(pair))
            report.add_warning(f"Duplicate connection {names} on '{line}' ({count} times)")

    for name in sorted(stations):
        if not network.lines_of(name):
            report.add_warning(f"Station '{name}' is not assigned to any line")
        if name not in connected:
            report.add_warning(f"Station '{name}' has no connections")


def _check_distance_accuracy(network, report):
    for conn in network.connections():
        distance = parse_distance(conn["distance"])
        label = f"{conn['source']} - {conn['dest']} ({conn['line']})"
        if distance is None:
            report.add_error(f"Invalid distance {conn['distance']!r} for {label}")
            continue
        if distance > MAX_REASONABLE_DISTANCE_M:
            report.add_warning(f"Unusually long distance {distance} m for {label}")
        elif distance < MIN_REASONABLE_DISTANCE_M:
            report.add_warning(f"Unusually short distance {distance} m for {label}")


def _check_connectivity(network, report):
    graph = network.graph
    vertices = graph.vertices()
    if not vertices:
        return
    start = vertices[0]
    seen = {start}
    queue = deque([start])
    while queue:
        v = queue.popleft()
        for edge in graph.adj(v):
            w = edge.other(v)
            if w not in seen:
                seen.add(w)
                queue.append(w)

    unreachable = [network.number_to_name[v] for v in vertices if v not in seen]
    if unreachable:
        preview = ", ".join(unreachable[:5])
        suffix = " ..." if len(unreachable) > 5 else ""
        report.add_warning(
            f"Network is disconnected: {len(unreachable)} station(s) unreachable "
            f"from '{network.number_to_name[start]}' ({preview}{suffix})"
        )
    else:
        report.add_info("Network connectivity check passed")
