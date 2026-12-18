"""Data integrity checks for the subway network (triggered by --check_data)."""

from collections import Counter

# Main lines that must be represented in the dataset (PRD section 4.1).
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range for distances between adjacent stations, in meters.
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


class DataChecker:
    """Runs coverage, connection and distance checks on a Graph.

    Attributes:
        coverageValid: station/line coverage check result.
        connectionValid: connection relationship check result.
        distanceValid: distance accuracy check result.
    """

    def __init__(self, graph):
        self.graph = graph
        self.coverageValid = False
        self.connectionValid = False
        self.distanceValid = False
        self.coverage_issues = []
        self.connection_issues = []
        self.distance_issues = []
        self.warnings = []

    def run(self):
        """Execute all checks. Returns True when every check passes."""
        self.warnings = []
        self.coverage_issues = self.check_coverage()
        self.connection_issues = self.check_connections()
        self.distance_issues = self.check_distances()
        self.coverageValid = not self.coverage_issues
        self.connectionValid = not self.connection_issues
        self.distanceValid = not self.distance_issues
        return self.all_valid()

    def all_valid(self):
        return self.coverageValid and self.connectionValid and self.distanceValid

    def check_coverage(self):
        """Verify that representative stations of the main lines are present."""
        issues = []
        graph = self.graph
        names = graph.station_names()
        if not names:
            return ["No stations loaded"]

        counts = Counter()
        for name in names:
            lines = graph.lines_of(name)
            if not lines:
                issues.append(f"Station '{name}' is not assigned to any line")
            for line in lines:
                counts[line.lower()] += 1

        for required in REQUIRED_MAIN_LINES:
            n = counts.get(required.lower(), 0)
            if n == 0:
                issues.append(f"Main line '{required}' has no stations in the dataset")
            elif n < 2:
                issues.append(f"Main line '{required}' has fewer than 2 stations")
        return issues

    def check_connections(self):
        """Verify connection endpoints, duplicates and per-station connectivity."""
        issues = []
        graph = self.graph
        incident = set()
        seen = set()

        for edge in graph.edges():
            src = graph.name_of(edge.source)
            dst = graph.name_of(edge.dest)
            if src is None or dst is None:
                issues.append(f"Connection {edge.source} -> {edge.dest} references an unknown station")
                continue
            incident.add(edge.source)
            incident.add(edge.dest)

            key = (edge.source, edge.dest, edge.line)
            if key in seen:
                issues.append(f"Duplicate connection '{src}' -> '{dst}' on '{edge.line}'")
            seen.add(key)

            if edge.line not in graph.lines_of(src) and edge.line not in graph.lines_of(dst):
                self.warnings.append(f"Connection '{src}' -> '{dst}' uses line "
                                     f"'{edge.line}' which neither station lists")

            if not graph.find_edges(edge.dest, edge.source):
                self.warnings.append(f"One-way connection '{src}' -> '{dst}' "
                                     f"(no reverse connection)")

        for name in graph.station_names():
            if graph.number_of(name) not in incident:
                issues.append(f"Station '{name}' has no connections")
        return issues

    def check_distances(self):
        """Verify that every distance is positive and in a plausible range."""
        issues = []
        for edge in self.graph.edges():
            d = edge.distance
            src = self.graph.name_of(edge.source)
            dst = self.graph.name_of(edge.dest)
            label = f"'{src}' -> '{dst}'"
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                issues.append(f"Distance {label} is not a positive number: {d!r}")
            elif d < MIN_PLAUSIBLE_DISTANCE_M or d > MAX_PLAUSIBLE_DISTANCE_M:
                issues.append(f"Distance {label} = {d} m is outside the plausible range "
                              f"[{MIN_PLAUSIBLE_DISTANCE_M}, {MAX_PLAUSIBLE_DISTANCE_M}] m")
        return issues

    def report(self):
        """Return a human-readable report of the last run."""
        lines = [
            "Data integrity check",
            f"  Stations: {len(self.graph.station_names())}, "
            f"connections: {self.graph.edge_count}, lines: {len(self.graph.all_lines())}",
            f"  Coverage   : {'PASS' if self.coverageValid else 'FAIL'}",
            f"  Connections: {'PASS' if self.connectionValid else 'FAIL'}",
            f"  Distances  : {'PASS' if self.distanceValid else 'FAIL'}",
        ]
        for title, issues in (("Coverage issues", self.coverage_issues),
                              ("Connection issues", self.connection_issues),
                              ("Distance issues", self.distance_issues)):
            if issues:
                lines.append(f"{title}:")
                lines.extend(f"  - {msg}" for msg in issues)
        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            lines.extend(f"  - {msg}" for msg in self.warnings[:10])
            if len(self.warnings) > 10:
                lines.append(f"  ... and {len(self.warnings) - 10} more")
        lines.append("Overall: " + ("VALID" if self.all_valid() else "INVALID"))
        return "\n".join(lines)
