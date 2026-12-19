"""Data integrity checks for the subway dataset.

Three families of checks are performed:
    * coverage     - required main lines are present and the network is not empty
    * connectivity - connection endpoints exist, lines are consistent, the graph is connected
    * distance     - distances are positive, plausible and consistent for duplicate links
"""

from dataclasses import dataclass, field

from network import normalize_name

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
MIN_DISTANCE_M = 100
MAX_DISTANCE_M = 10000


@dataclass
class IntegrityReport:
    """Result of a data integrity run."""

    coverage_check_passed: bool = False
    connectivity_check_passed: bool = False
    distance_check_passed: bool = False
    coverage_issues: list = field(default_factory=list)
    connectivity_issues: list = field(default_factory=list)
    distance_issues: list = field(default_factory=list)

    @property
    def passed(self):
        """True only if every check passed."""
        return self.coverage_check_passed and self.connectivity_check_passed and self.distance_check_passed

    def to_text(self):
        """Human readable summary of the report."""
        lines = ["Data integrity check"]
        sections = (
            ("Coverage", self.coverage_check_passed, self.coverage_issues),
            ("Connectivity", self.connectivity_check_passed, self.connectivity_issues),
            ("Distance accuracy", self.distance_check_passed, self.distance_issues),
        )
        for title, ok, issues in sections:
            lines.append(f"  {title}: {'PASS' if ok else 'FAIL'}")
            for issue in issues:
                lines.append(f"    - {issue}")
        lines.append(f"Overall: {'PASS' if self.passed else 'FAIL'}")
        return "\n".join(lines)


class DataIntegrityChecker:
    """Runs the coverage, connectivity and distance checks."""

    def __init__(self, required_lines=REQUIRED_LINES, min_distance=MIN_DISTANCE_M, max_distance=MAX_DISTANCE_M):
        self.required_lines = tuple(required_lines)
        self.min_distance = min_distance
        self.max_distance = max_distance
        self.coverage_check_passed = False
        self.connectivity_check_passed = False
        self.distance_check_passed = False

    def run(self, raw_data, network):
        """Execute all checks.

        Args:
            raw_data: The dict loaded from the data file.
            network: The SubwayNetwork built from raw_data.

        Returns:
            IntegrityReport: The detailed result.
        """
        report = IntegrityReport()
        report.coverage_issues = self._check_coverage(network)
        report.connectivity_issues = self._check_connectivity(raw_data, network)
        report.distance_issues = self._check_distances(raw_data, network)
        report.coverage_check_passed = not report.coverage_issues
        report.connectivity_check_passed = not report.connectivity_issues
        report.distance_check_passed = not report.distance_issues

        self.coverage_check_passed = report.coverage_check_passed
        self.connectivity_check_passed = report.connectivity_check_passed
        self.distance_check_passed = report.distance_check_passed
        return report

    def _check_coverage(self, network):
        """Verify that the network is non-empty and that required main lines are present."""
        issues = []
        if not network.stations:
            issues.append("No stations are defined")
            return issues
        known = {normalize_name(line) for line in network.lines}
        for line in self.required_lines:
            if normalize_name(line) not in known:
                issues.append(f"Required line '{line}' is missing")
            elif not network.line_stations.get(network.resolve_line_name(line)):
                issues.append(f"Required line '{line}' has no stations")
        return issues

    def _check_connectivity(self, raw_data, network):
        """Verify endpoint existence, line membership, isolated stations and graph connectivity."""
        issues = []
        station_lines = {}
        for item in raw_data.get("stations", []):
            name = str(item.get("name", "")).strip()
            station_lines[name] = {str(line).strip() for line in item.get("lines", [])}

        for index, conn in enumerate(raw_data.get("connections", [])):
            source = str(conn.get("source", "")).strip()
            dest = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            if source not in station_lines:
                issues.append(f"Connection #{index}: source station '{source}' is not listed in stations")
            if dest not in station_lines:
                issues.append(f"Connection #{index}: destination station '{dest}' is not listed in stations")
            if source == dest:
                issues.append(f"Connection #{index}: station '{source}' connects to itself")
            for name in (source, dest):
                if name in station_lines and line not in station_lines[name]:
                    issues.append(f"Connection #{index}: station '{name}' does not serve line '{line}'")

        for index, conn in enumerate(network.skipped_connections):
            issues.append(f"Connection skipped while building network: {conn}")

        graph = network.graph
        for name, number in network.station_to_number.items():
            if not graph.neighbors(number):
                issues.append(f"Station '{name}' has no connections")

        if network.graph.node_count:
            seen = set()
            components = []
            for node in graph.nodes():
                if node in seen:
                    continue
                seen.add(node)
                stack = [node]
                size = 0
                while stack:
                    current = stack.pop()
                    size += 1
                    for edge in graph.neighbors(current):
                        if edge.dest not in seen:
                            seen.add(edge.dest)
                            stack.append(edge.dest)
                components.append(size)
            if len(components) > 1:
                issues.append(f"Network is split into {len(components)} disconnected components: sizes {components}")
        return issues

    def _check_distances(self, raw_data, network):
        """Verify that distances are numeric, in a plausible range and consistent for duplicate links."""
        issues = []
        seen_pairs = {}
        for index, conn in enumerate(raw_data.get("connections", [])):
            distance = conn.get("distance")
            source = str(conn.get("source", "")).strip()
            dest = str(conn.get("dest", "")).strip()
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                issues.append(f"Connection #{index} ({source}-{dest}): distance {distance!r} is not a number")
                continue
            if distance <= 0:
                issues.append(f"Connection #{index} ({source}-{dest}): distance {distance} must be positive")
                continue
            if distance < self.min_distance or distance > self.max_distance:
                issues.append(
                    f"Connection #{index} ({source}-{dest}): distance {distance} m is outside "
                    f"the plausible range {self.min_distance}-{self.max_distance} m"
                )
            key = tuple(sorted((source, dest)))
            if key in seen_pairs and seen_pairs[key] != distance:
                issues.append(
                    f"Inconsistent distances between {key[0]} and {key[1]}: "
                    f"{seen_pairs[key]} m and {distance} m"
                )
            seen_pairs.setdefault(key, distance)
        return issues
