"""Data integrity checks for the subway network (``--check_data``).

Checks performed:
    * station coverage: main lines and representative stations are present;
    * connection integrity: endpoints exist, no duplicates, no isolated
      stations, one-way links reported, network connectivity;
    * distance accuracy: distances are positive and plausible, and two
      directions of the same link agree.
"""

from collections import deque

REQUIRED_LINES = (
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

REPRESENTATIVE_STATIONS = ("Dongzhimen", "Xizhimen", "Xidan", "Fuxingmen")

# Distances above this value (meters) are reported as suspicious.
MAX_REASONABLE_DISTANCE_M = 8000


class IntegrityReport:
    """Collects errors, warnings and informational notes."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.notes = []

    def error(self, message):
        self.errors.append(message)

    def warn(self, message):
        self.warnings.append(message)

    def note(self, message):
        self.notes.append(message)

    def is_ok(self):
        """Return True when no errors were recorded."""
        return not self.errors

    def render(self):
        """Return a human-readable text report."""
        lines = [
            "Data integrity check: " + ("PASSED" if self.is_ok() else "FAILED"),
        ]
        for note in self.notes:
            lines.append(f"  [info]    {note}")
        for message in self.errors:
            lines.append(f"  [error]   {message}")
        for message in self.warnings:
            lines.append(f"  [warning] {message}")
        lines.append(
            f"Summary: {len(self.errors)} error(s), {len(self.warnings)} warning(s)"
        )
        return "\n".join(lines)


def check_station_coverage(network, report):
    """Verify that main lines and representative stations are covered."""
    lines = set(network.all_lines())
    for line in REQUIRED_LINES:
        if line not in lines:
            report.warn(f"Main line '{line}' has no stations in the dataset")
    for name in REPRESENTATIVE_STATIONS:
        if name not in network.station_to_number:
            report.warn(f"Representative station '{name}' is missing")
    for name in network.station_to_number:
        if not network.get_lines_of(name):
            report.warn(f"Station '{name}' has no line information")
    report.note(
        f"{len(network.station_to_number)} stations, {len(lines)} lines in dataset"
    )


def _reachable(start, neighbours):
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in neighbours(node):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def check_connections(network, report):
    """Verify endpoints, duplicates, one-way links, isolation and connectivity."""
    graph = network.graph
    names = network.number_to_station
    seen = {}
    reverse_adj = {number: [] for number in names}
    line_check_done = set()

    for edge in graph.edges():
        src_name = names.get(edge.source)
        dst_name = names.get(edge.dest)
        if src_name is None or dst_name is None:
            report.error(f"Connection references unknown station number: {edge}")
            continue
        if edge.source == edge.dest:
            report.error(f"Self-loop connection at '{src_name}' ({edge.line})")
        key = (edge.source, edge.dest, edge.line)
        seen[key] = seen.get(key, 0) + 1
        reverse_adj.setdefault(edge.dest, []).append(edge.source)

        if (edge.line, src_name, dst_name) not in line_check_done:
            line_check_done.add((edge.line, src_name, dst_name))
            src_lines = network.get_lines_of(src_name)
            dst_lines = network.get_lines_of(dst_name)
            if edge.line not in src_lines or edge.line not in dst_lines:
                report.warn(
                    f"Connection '{src_name}' -> '{dst_name}' on '{edge.line}' "
                    "is not listed in both stations' lines"
                )
            reverse = graph.get_edges(edge.dest, edge.source)
            if not any(e.line == edge.line for e in reverse):
                report.warn(
                    f"One-way connection '{src_name}' -> '{dst_name}' on "
                    f"'{edge.line}' (no reverse direction listed)"
                )

    for key, count in seen.items():
        if count > 1:
            src_name = names[key[0]]
            dst_name = names[key[1]]
            report.error(
                f"Duplicate connection '{src_name}' -> '{dst_name}' on '{key[2]}'"
            )

    for number, name in names.items():
        if not graph.adjacent(number) and not reverse_adj.get(number):
            report.error(f"Station '{name}' has no connections")

    if names:
        start = next(iter(names))
        forward = _reachable(start, lambda u: [e.dest for e in graph.adjacent(u)])
        backward = _reachable(start, lambda u: reverse_adj.get(u, []))
        unreachable = [
            names[n] for n in names if n not in forward or n not in backward
        ]
        if unreachable:
            report.error(
                f"{len(unreachable)} station(s) are not mutually reachable with "
                f"'{names[start]}', e.g. {', '.join(unreachable[:5])}"
            )
    report.note(f"{graph.num_edges} directed connections in dataset")


def check_distances(network, report):
    """Verify that distances are positive, plausible and symmetric."""
    graph = network.graph
    names = network.number_to_station
    for edge in graph.edges():
        src_name = names.get(edge.source, str(edge.source))
        dst_name = names.get(edge.dest, str(edge.dest))
        if not edge.distance > 0:
            report.error(
                f"Non-positive distance {edge.distance} m on "
                f"'{src_name}' -> '{dst_name}' ({edge.line})"
            )
        elif edge.distance > MAX_REASONABLE_DISTANCE_M:
            report.warn(
                f"Suspicious distance {edge.distance} m on "
                f"'{src_name}' -> '{dst_name}' ({edge.line})"
            )
        for reverse in graph.get_edges(edge.dest, edge.source):
            if reverse.line == edge.line and reverse.distance != edge.distance:
                report.warn(
                    f"Asymmetric distance on '{src_name}' <-> '{dst_name}' "
                    f"({edge.line}): {edge.distance} m vs {reverse.distance} m"
                )


def run_integrity_check(network):
    """Run all integrity checks and return an ``IntegrityReport``."""
    report = IntegrityReport()
    check_station_coverage(network, report)
    check_connections(network, report)
    check_distances(network, report)
    return report
