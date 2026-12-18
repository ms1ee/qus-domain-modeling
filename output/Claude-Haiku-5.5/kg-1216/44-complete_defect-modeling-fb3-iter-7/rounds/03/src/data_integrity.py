"""Data integrity checks for the subway network: coverage, connections and distances."""

# Main lines that the dataset is expected to cover.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations that must exist in the dataset.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("苹果园", "西单", "天安门东"),
    "Line 2": ("西直门", "建国门", "车公庄"),
}

MIN_SEGMENT_DISTANCE_M = 1
MAX_SEGMENT_DISTANCE_M = 10000


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks against a SubwayNetwork."""

    def __init__(self):
        self.coverageCheckPassed = False
        self.connectionCheckPassed = False
        self.distanceCheckPassed = False
        self.messages = []

    def run(self, network):
        """Execute all checks. Returns self for convenience."""
        self.messages = []
        self.coverageCheckPassed = self._check_coverage(network)
        self.connectionCheckPassed = self._check_connections(network)
        self.distanceCheckPassed = self._check_distances(network)
        return self

    def passed(self):
        """Return True if all checks passed."""
        return self.coverageCheckPassed and self.connectionCheckPassed and self.distanceCheckPassed

    def report_lines(self):
        """Return human-readable lines summarising the check results."""
        def status(flag):
            return "PASS" if flag else "FAIL"
        lines = [
            f"[{status(self.coverageCheckPassed)}] station coverage",
            f"[{status(self.connectionCheckPassed)}] connection integrity",
            f"[{status(self.distanceCheckPassed)}] distance accuracy",
        ]
        lines.extend(f"  - {message}" for message in self.messages)
        lines.append("Overall: " + ("PASSED" if self.passed() else "FAILED"))
        return lines

    def _fail(self, message):
        self.messages.append(message)

    def _check_coverage(self, network):
        ok = True
        if network.graph.node_count == 0:
            self._fail("network contains no stations")
            return False
        present_lines = set(network.line_names())
        for line in MAIN_LINES:
            if line not in present_lines:
                self._fail(f"main line '{line}' is not covered by the dataset")
                ok = False
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for station in stations:
                if not network.has_station(station):
                    self._fail(f"representative station '{station}' of {line} is missing")
                    ok = False
        return ok

    def _check_connections(self, network):
        ok = True
        graph = network.graph
        for record in network.connections:
            source, dest, line = record["source"], record["dest"], record["line"]
            if not network.has_station(source) or not network.has_station(dest):
                self._fail(f"connection {source}-{dest} references an unknown station")
                ok = False
                continue
            if source == dest:
                self._fail(f"connection starts and ends at the same station '{source}'")
                ok = False
            for endpoint in (source, dest):
                if line not in graph.get_station_lines(endpoint):
                    self._fail(f"station '{endpoint}' is not registered on line '{line}'")
                    ok = False

        for name, number in network.station_to_number.items():
            if not graph.adj(number):
                self._fail(f"station '{name}' has no connections")
                ok = False

        if not network.is_connected():
            self._fail("the network is not fully connected")
            ok = False
        return ok

    def _check_distances(self, network):
        ok = True
        if not network.connections:
            self._fail("network contains no connections")
            return False
        seen = set()
        for record in network.connections:
            distance = record["distance"]
            label = f"{record['source']}-{record['dest']} ({record['line']})"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self._fail(f"connection {label} has a non-numeric distance")
                ok = False
            elif not (MIN_SEGMENT_DISTANCE_M <= distance <= MAX_SEGMENT_DISTANCE_M):
                self._fail(f"connection {label} has an implausible distance {distance} m")
                ok = False
            key = (frozenset((record["source"], record["dest"])), record["line"])
            if key in seen:
                self._fail(f"duplicate connection {label}")
                ok = False
            seen.add(key)
        return ok
