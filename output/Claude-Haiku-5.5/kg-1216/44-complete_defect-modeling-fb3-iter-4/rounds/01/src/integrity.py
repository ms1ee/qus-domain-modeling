"""Data integrity checks for the subway network (triggered by --check_data)."""

from network import SubwayNetwork  # noqa: F401  (used for documentation of the checked type)

# Lines whose presence in the dataset is required (Section 4.1 of the PRD).
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations expected on the main lines (coverage check).
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Tiananmen East"),
    "Line 2": ("Xizhimen", "Jishuitan"),
    "Line 4": ("Gaoliangqiao",),
    "Line 5": ("Songjiazhuang",),
    "Line 10": ("Zhichunlu",),
    "Line 13": ("Huilongguan",),
}

# Plausible upper bound for a single inter-station distance, in meters.
MAX_SEGMENT_DISTANCE_METERS = 10000


class DataIntegrityChecker:
    """Runs coverage, connection, distance and connectivity checks on a SubwayNetwork.

    Attributes:
        passed: True if no error was detected by the last check() call.
        errors: List of human-readable error messages from the last check() call.
    """

    def __init__(self):
        self.passed = True
        self.errors = []

    def _error(self, message):
        self.errors.append(message)
        self.passed = False

    def check(self, network):
        """Run all integrity checks.

        Args:
            network: SubwayNetwork to validate.

        Returns:
            bool: True if the data passed all checks.
        """
        self.passed = True
        self.errors = []
        self._check_station_coverage(network)
        self._check_connections(network)
        self._check_distances(network)
        self._check_connectivity(network)
        return self.passed

    def report(self):
        """Return a human-readable summary of the last check."""
        if self.passed:
            return "Data integrity check: PASSED"
        lines = ["Data integrity check: FAILED (%d issue(s))" % len(self.errors)]
        for idx, message in enumerate(self.errors, 1):
            lines.append("  %d. %s" % (idx, message))
        return "\n".join(lines)

    def _check_station_coverage(self, network):
        """Verify that required lines and representative stations are present."""
        available_lines = set(network.line_names())
        for line in REQUIRED_LINES:
            if line not in available_lines:
                self._error("required line '%s' is missing from the data" % line)

        available_stations = set(network.station_names())
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for station in stations:
                if station not in available_stations:
                    self._error("representative station '%s' of %s is missing" % (station, line))

    def _check_connections(self, network):
        """Verify connection references, line registration and duplicates."""
        declared = network.declared_stations
        seen = set()
        for idx, conn in enumerate(network.connections, 1):
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            for end in (source, dest):
                if end not in declared:
                    self._error("connection #%d references undeclared station '%s'" % (idx, end))
                elif line not in declared[end]:
                    self._error("station '%s' is not registered on line '%s' (connection #%d)"
                                % (end, line, idx))
            if source == dest:
                self._error("connection #%d links station '%s' to itself" % (idx, source))
            key = (frozenset((source, dest)), line)
            if key in seen:
                self._error("duplicate connection between '%s' and '%s' on '%s'" % (source, dest, line))
            seen.add(key)

        for name, lines in declared.items():
            if not lines:
                self._error("station '%s' is not assigned to any line" % name)
            number = network.station_to_number.get(name)
            if number is not None and not network.graph.adj(number):
                self._error("station '%s' has no connections" % name)

    def _check_distances(self, network):
        """Verify that every distance is a positive integer within the plausible range."""
        for idx, conn in enumerate(network.connections, 1):
            distance = conn["distance"]
            if isinstance(distance, bool) or not isinstance(distance, int):
                self._error("connection #%d distance %r is not an integer" % (idx, distance))
            elif distance <= 0 or distance > MAX_SEGMENT_DISTANCE_METERS:
                self._error("connection #%d distance %d m is outside the plausible range (1-%d m)"
                            % (idx, distance, MAX_SEGMENT_DISTANCE_METERS))

    def _check_connectivity(self, network):
        """Verify that the whole network forms a single connected component."""
        graph = network.graph
        nodes = graph.nodes()
        if not nodes:
            self._error("the network contains no stations")
            return
        visited = {nodes[0]}
        stack = [nodes[0]]
        while stack:
            vertex = stack.pop()
            for edge in graph.adj(vertex):
                if edge.dest not in visited:
                    visited.add(edge.dest)
                    stack.append(edge.dest)
        if len(visited) != len(nodes):
            self._error("%d station(s) are not connected to the main network" % (len(nodes) - len(visited)))
