"""Data integrity checks for the subway network.

Checks performed:
    * Coverage: representative main lines exist and have stations.
    * Station data: every station is served by at least one line.
    * Connections: endpoints exist, lines are consistent, no duplicates.
    * Accuracy: distances are positive and within plausible bounds.
    * Connectivity: all stations are reachable from each other.
"""
from dataclasses import dataclass, field

REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


@dataclass
class DataIntegrityReport:
    """Outcome of an integrity check.

    Attributes:
        issues: Human-readable descriptions of every problem found.
    """

    issues: list = field(default_factory=list)

    def add_issue(self, message):
        """Record a new issue."""
        self.issues.append(message)

    @property
    def passed(self):
        """True when no issue was found."""
        return not self.issues

    @property
    def issue_count(self):
        """Number of recorded issues."""
        return len(self.issues)

    def summary_lines(self):
        """Return console-friendly lines describing the result."""
        if self.passed:
            return ["Data integrity check: PASSED (0 issues)"]
        lines = [f"Data integrity check: FAILED ({self.issue_count} issues)"]
        lines.extend(f"  - {issue}" for issue in self.issues)
        return lines


def check_integrity(network, required_lines=REQUIRED_MAIN_LINES) -> DataIntegrityReport:
    """Run all integrity checks on ``network`` and return the report."""
    report = DataIntegrityReport()

    # 1. Coverage of main lines.
    for line in required_lines:
        official = network.find_line(line)
        if official is None:
            report.add_issue(f"coverage: main line '{line}' is missing")
        elif len(network.stations_of_line(official)) < 2:
            report.add_issue(f"coverage: main line '{line}' has fewer than 2 stations")
    if network.station_count == 0:
        report.add_issue("coverage: the network contains no stations")

    # 2. Station data.
    for name in network.station_names():
        if not network.lines_of(name):
            report.add_issue(f"station '{name}' is not served by any line")

    # 3 & 4. Connection integrity and distance accuracy.
    seen = set()
    for edge in network.graph.edges():
        src = network.name_of(edge.source)
        dst = network.name_of(edge.dest)
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in seen:
            report.add_issue(f"connection: duplicate '{src}' - '{dst}' on '{edge.line}'")
        seen.add(key)

        if edge.line not in network.lines_of(src) or edge.line not in network.lines_of(dst):
            report.add_issue(f"connection: '{src}' - '{dst}' not registered on line '{edge.line}'")

        dist = edge.distance
        if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist <= 0:
            report.add_issue(f"accuracy: invalid distance {dist!r} for '{src}' - '{dst}'")
        elif not MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M:
            report.add_issue(
                f"accuracy: distance {dist} m for '{src}' - '{dst}' is outside "
                f"[{MIN_PLAUSIBLE_DISTANCE_M}, {MAX_PLAUSIBLE_DISTANCE_M}] m"
            )

    # 5. Connectivity (breadth-first search over the undirected graph).
    if network.station_count:
        start = network.graph.vertices()[0]
        visited = {start}
        frontier = [start]
        while frontier:
            current = frontier.pop()
            for edge in network.graph.adjacent(current):
                nxt = edge.other_end(current)
                if nxt not in visited:
                    visited.add(nxt)
                    frontier.append(nxt)
        unreachable = [network.name_of(v) for v in network.graph.vertices() if v not in visited]
        if unreachable:
            sample = ", ".join(unreachable[:5])
            report.add_issue(
                f"connectivity: {len(unreachable)} station(s) unreachable from "
                f"'{network.name_of(start)}' (e.g. {sample})"
            )
    return report
