"""Data integrity checks for the subway network (triggered by --check_data)."""
from dataclasses import dataclass, field

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_STATIONS_PER_MAIN_LINE = 2
MIN_VALID_DISTANCE_M = 100
MAX_VALID_DISTANCE_M = 10000


@dataclass
class DataIntegrityReport:
    """Outcome of a data integrity check."""

    passed: bool = True
    issues: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def add_issue(self, message):
        self.issues.append(message)
        self.passed = False

    def add_warning(self, message):
        self.warnings.append(message)

    def format(self):
        """Human-readable text of the report."""
        lines = ["Data integrity check: " + ("PASSED" if self.passed else "FAILED")]
        for issue in self.issues:
            lines.append(f"  [ISSUE]   {issue}")
        for warning in self.warnings:
            lines.append(f"  [WARNING] {warning}")
        if not self.issues and not self.warnings:
            lines.append("  No issues found.")
        return "\n".join(lines)


def _check_station_coverage(network, main_lines, report):
    """Verify that every main line has representative stations."""
    names = network.station_names()
    if not names:
        report.add_issue("the network contains no stations")
        return
    for line in main_lines:
        count = sum(1 for name in names if line in network.get_station_lines(name))
        if count == 0:
            report.add_issue(f"main line '{line}' has no stations in the network")
        elif count < MIN_STATIONS_PER_MAIN_LINE:
            report.add_issue(f"main line '{line}' has only {count} station(s); "
                             f"expected at least {MIN_STATIONS_PER_MAIN_LINE}")


def _check_connection_integrity(network, report):
    """Verify endpoints, line membership and duplicates of connections."""
    known = set(network.station_names())
    seen = set()
    for index, conn in enumerate(network.connections, start=1):
        src = conn.get("source")
        dst = conn.get("dest")
        line = conn.get("line")
        label = f"connection #{index} ({src} - {dst}, {line})"
        if src not in known:
            report.add_issue(f"{label}: source station is not in the station list")
        if dst not in known:
            report.add_issue(f"{label}: destination station is not in the station list")
        if src == dst:
            report.add_issue(f"{label}: connection links a station to itself")
        for endpoint in (src, dst):
            if endpoint in known and line not in network.get_station_lines(endpoint):
                report.add_issue(f"{label}: station '{endpoint}' is not served by line '{line}'")
        key = (line, frozenset((src, dst)))
        if key in seen:
            report.add_issue(f"{label}: duplicate connection")
        seen.add(key)


def _check_distance_accuracy(network, report):
    """Verify distances are numeric and within plausible bounds."""
    for index, conn in enumerate(network.connections, start=1):
        distance = conn.get("distance")
        label = f"connection #{index} ({conn.get('source')} - {conn.get('dest')})"
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            report.add_issue(f"{label}: distance is not numeric")
            continue
        if isinstance(distance, float) and not distance.is_integer():
            report.add_warning(f"{label}: distance {distance} is not a whole number of metres")
        if distance < MIN_VALID_DISTANCE_M or distance > MAX_VALID_DISTANCE_M:
            report.add_issue(f"{label}: distance {distance} m is outside the expected range "
                             f"[{MIN_VALID_DISTANCE_M}, {MAX_VALID_DISTANCE_M}] m")


def _count_components(graph):
    """Number of connected components of the station graph."""
    seen = set()
    count = 0
    for vertex in graph.vertices():
        if vertex in seen:
            continue
        count += 1
        seen.add(vertex)
        stack = [vertex]
        while stack:
            current = stack.pop()
            for edge in graph.adj(current):
                nxt = edge.other(current)
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
    return count


def _check_connectivity(network, report):
    """Warn about isolated stations and disconnected parts of the network."""
    for name in network.station_names():
        number = network.get_station_number(name)
        if network.graph.degree(number) == 0:
            report.add_warning(f"station '{name}' has no connections")
    components = _count_components(network.graph)
    if components > 1:
        report.add_warning(f"the network is split into {components} disconnected components")


def check_network(network, main_lines=MAIN_LINES):
    """Run all integrity checks on ``network`` and return a DataIntegrityReport."""
    report = DataIntegrityReport()
    _check_station_coverage(network, main_lines, report)
    _check_connection_integrity(network, report)
    _check_distance_accuracy(network, report)
    _check_connectivity(network, report)
    return report
