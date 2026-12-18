"""Data integrity checks for the subway network (triggered by --check_data)."""

from collections import deque

# Main lines that must be present in the dataset.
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

# Representative stations that must be present for coverage checks.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Tiananmen West"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
    "Line 5": ("Songjiazhuang",),
    "Line 13": ("Xizhimen",),
}

MAX_SEGMENT_DISTANCE_M = 10000
SUSPICIOUS_MIN_DISTANCE_M = 100


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork.

    Attributes:
        coverageCheckPassed: result of the station/line coverage check.
        connectionCheckPassed: result of the connection relationship check.
        distanceCheckPassed: result of the distance accuracy check.
        messages: list of "ERROR: ..." and "WARNING: ..." messages.
    """

    def __init__(self):
        self.coverageCheckPassed = False
        self.connectionCheckPassed = False
        self.distanceCheckPassed = False
        self.messages = []

    def _error(self, text):
        self.messages.append(f"ERROR: {text}")

    def _warning(self, text):
        self.messages.append(f"WARNING: {text}")

    def run(self, network):
        """Execute all checks and return True if every check passed."""
        self.messages = []
        self.coverageCheckPassed = self.check_coverage(network)
        self.connectionCheckPassed = self.check_connections(network)
        self.distanceCheckPassed = self.check_distances(network)
        return self.all_passed()

    def all_passed(self):
        """Return True if all three checks passed."""
        return (
            self.coverageCheckPassed and self.connectionCheckPassed and self.distanceCheckPassed
        )

    def check_coverage(self, network):
        """Verify that main lines and representative stations are present."""
        passed = True
        if not network.station_names():
            self._error("no stations found in the dataset")
            return False
        for line in REQUIRED_LINES:
            if line not in network.lines:
                self._error(f"required line '{line}' is missing")
                passed = False
            elif not network.get_line_stations(line):
                self._error(f"line '{line}' has no stations")
                passed = False
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for station in stations:
                if not network.has_station(station):
                    self._error(f"representative station '{station}' of {line} is missing")
                    passed = False
        return passed

    def check_connections(self, network):
        """Verify connection relationships between stations and lines."""
        passed = True
        for name in sorted(set(network.undeclared_stations)):
            self._error(f"station '{name}' is referenced by connections but not declared")
            passed = False
        for conn in network.invalid_connections:
            self._error(f"invalid connection record skipped: {conn}")
            passed = False

        graph = network.graph
        for number in graph.vertices():
            name = network.get_station_name(number)
            edges = graph.neighbors(number)
            if not edges:
                self._warning(f"station '{name}' has no connections")
            for edge in edges:
                if edge.source >= edge.dest:
                    continue
                source_name = network.get_station_name(edge.source)
                dest_name = network.get_station_name(edge.dest)
                for endpoint in (source_name, dest_name):
                    if edge.line not in graph.station_lines.get(endpoint, []):
                        self._error(
                            f"connection {source_name} - {dest_name} on '{edge.line}': "
                            f"'{endpoint}' is not listed as serving that line"
                        )
                        passed = False

        components = self._count_components(network)
        if components > 1:
            self._warning(f"network has {components} disconnected components")
        return passed

    @staticmethod
    def _count_components(network):
        """Count connected components of the station graph."""
        graph = network.graph
        seen = set()
        count = 0
        for start in graph.vertices():
            if start in seen:
                continue
            count += 1
            queue = deque([start])
            seen.add(start)
            while queue:
                current = queue.popleft()
                for edge in graph.neighbors(current):
                    if edge.dest not in seen:
                        seen.add(edge.dest)
                        queue.append(edge.dest)
        return count

    def check_distances(self, network):
        """Verify that distances are positive, plausible and consistent."""
        passed = True
        pairs = {}
        graph = network.graph
        for number in graph.vertices():
            for edge in graph.neighbors(number):
                if edge.source >= edge.dest:
                    continue
                source_name = network.get_station_name(edge.source)
                dest_name = network.get_station_name(edge.dest)
                distance = edge.distance
                if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                    self._error(f"{source_name} - {dest_name}: distance is not a number")
                    passed = False
                    continue
                if distance <= 0:
                    self._error(f"{source_name} - {dest_name}: distance must be positive")
                    passed = False
                    continue
                if distance > MAX_SEGMENT_DISTANCE_M:
                    self._error(
                        f"{source_name} - {dest_name}: distance {distance} m exceeds "
                        f"{MAX_SEGMENT_DISTANCE_M} m"
                    )
                    passed = False
                if distance < SUSPICIOUS_MIN_DISTANCE_M:
                    self._warning(
                        f"{source_name} - {dest_name}: distance {distance} m is unusually short"
                    )
                key = (edge.source, edge.dest)
                pairs.setdefault(key, []).append((edge.line, distance, source_name, dest_name))

        for entries in pairs.values():
            lines = [entry[0] for entry in entries]
            if len(set(lines)) != len(lines):
                _, _, a, b = entries[0]
                self._error(f"{a} - {b}: duplicate connection on the same line")
                passed = False
        return passed

    def report(self):
        """Return a human-readable summary of the check results."""
        lines = ["Data integrity check report", "-" * 30]
        lines.append(f"Coverage check:   {'PASSED' if self.coverageCheckPassed else 'FAILED'}")
        lines.append(f"Connection check: {'PASSED' if self.connectionCheckPassed else 'FAILED'}")
        lines.append(f"Distance check:   {'PASSED' if self.distanceCheckPassed else 'FAILED'}")
        if self.messages:
            lines.append("")
            lines.extend(self.messages)
        else:
            lines.append("")
            lines.append("No issues found.")
        lines.append("")
        lines.append(f"Overall: {'PASSED' if self.all_passed() else 'FAILED'}")
        return "\n".join(lines)
