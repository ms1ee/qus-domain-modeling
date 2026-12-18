"""Data integrity checks for the subway network (--check_data)."""

from __future__ import annotations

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

# Representative stations that must be present in the dataset.
REPRESENTATIVE_STATIONS = ("Pingguoyuan", "Dongzhimen", "Songjiazhuang")

MIN_SEGMENT_DISTANCE_M = 100
MAX_SEGMENT_DISTANCE_M = 10000


class IntegrityChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork.

    Attributes:
        main_line_coverage_ok: True if station coverage checks passed.
        connection_check_ok: True if connection checks passed.
        distance_check_ok: True if distance checks passed.
        issues: List of human-readable problem descriptions.
    """

    def __init__(self):
        self.main_line_coverage_ok = True
        self.connection_check_ok = True
        self.distance_check_ok = True
        self.issues = []

    @property
    def all_ok(self):
        """True if every check passed."""
        return self.main_line_coverage_ok and self.connection_check_ok and self.distance_check_ok

    def run(self, network):
        """Run all checks and store the results.

        Returns:
            bool: True if the data passed all checks.
        """
        coverage = self._check_coverage(network)
        connections = self._check_connections(network)
        distances = self._check_distances(network)
        self.main_line_coverage_ok = not coverage
        self.connection_check_ok = not connections
        self.distance_check_ok = not distances
        self.issues = coverage + connections + distances
        return self.all_ok

    def _check_coverage(self, network):
        """Verify that main lines and representative stations are present."""
        issues = []
        available = set(network.line_names())
        for line in MAIN_LINES:
            if line not in available:
                issues.append(f"Main line '{line}' is missing from the dataset")
            elif len(network.lines.get(line, [])) < 2:
                issues.append(f"Main line '{line}' has fewer than 2 stations")
        for station in REPRESENTATIVE_STATIONS:
            if not network.has_station(station):
                issues.append(f"Representative station '{station}' is missing")
        return issues

    def _check_connections(self, network):
        """Verify connection relationships and network connectivity."""
        issues = []
        graph = network.graph
        for vertex, edges in graph.adjacency_list.items():
            if not edges:
                issues.append(f"Station '{network.name_of(vertex)}' has no connections")

        for edge in graph.iter_undirected_edges():
            name_a = network.name_of(edge.source)
            name_b = network.name_of(edge.dest)
            if edge.source == edge.dest:
                issues.append(f"Self-loop connection at '{name_a}'")
            for name in (name_a, name_b):
                if edge.line not in graph.station_lines.get(name, []):
                    issues.append(
                        f"Connection {name_a}-{name_b} on '{edge.line}' but '{name}' is not listed on that line"
                    )

        visited = set()
        components = 0
        for vertex in graph.adjacency_list:
            if vertex in visited:
                continue
            components += 1
            visited.add(vertex)
            stack = [vertex]
            while stack:
                current = stack.pop()
                for edge in graph.adjacency_list[current]:
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        stack.append(edge.dest)
        if components > 1:
            issues.append(f"Network is split into {components} disconnected components")
        return issues

    def _check_distances(self, network):
        """Verify distance values are positive, plausible and not duplicated."""
        issues = []
        seen = set()
        for edge in network.graph.iter_undirected_edges():
            name_a = network.name_of(edge.source)
            name_b = network.name_of(edge.dest)
            distance = edge.distance
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                issues.append(f"Invalid distance {distance!r} between '{name_a}' and '{name_b}'")
            elif not (MIN_SEGMENT_DISTANCE_M <= distance <= MAX_SEGMENT_DISTANCE_M):
                issues.append(
                    f"Suspicious distance {distance} m between '{name_a}' and '{name_b}' on '{edge.line}'"
                )
            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            if key in seen:
                issues.append(f"Duplicate connection {name_a}-{name_b} on '{edge.line}'")
            seen.add(key)
        return issues

    def summary(self):
        """Return a human-readable summary of the check results."""
        lines = [
            "Data integrity check",
            f"  Main line coverage: {'OK' if self.main_line_coverage_ok else 'FAILED'}",
            f"  Connection check:   {'OK' if self.connection_check_ok else 'FAILED'}",
            f"  Distance check:     {'OK' if self.distance_check_ok else 'FAILED'}",
            f"  Overall:            {'PASSED' if self.all_ok else 'FAILED'}",
        ]
        if self.issues:
            lines.append("Issues:")
            lines.extend(f"  - {issue}" for issue in self.issues)
        return "\n".join(lines)
