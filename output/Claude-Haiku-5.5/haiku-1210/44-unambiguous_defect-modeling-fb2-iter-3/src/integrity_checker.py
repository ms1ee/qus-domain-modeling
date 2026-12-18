"""Data integrity checks for the subway network (triggered by --check_data)."""

# Representative stations expected on each main line. Missing lines or
# stations are reported as errors.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "四惠东"],
    "Line 2": ["西直门", "东直门"],
    "Line 4": ["安河桥北", "公益西桥"],
    "Line 5": ["天通苑北", "宋家庄"],
    "Line 6": ["草房", "海淀五路居"],
    "Line 8": ["朱辛庄", "南锣鼓巷"],
    "Line 10": ["巴沟", "国贸"],
    "Line 13": ["立水桥", "回龙观"],
    "Line 14": ["张郭庄", "东管头南"],
    "Line 15": ["俸伯", "顺义"],
    "Changping Line": ["昌平", "西二旗"],
    "Yizhuang Line": ["宋家庄", "亦庄火车站"],
    "Fangshan Line": ["郭公庄", "苏庄"],
    "Airport Line": ["东直门", "T3航站楼"],
}

# Distances above this value (meters) are reported as suspicious warnings.
MAX_REASONABLE_DISTANCE_M = 8000


class DataIntegrityChecker:
    """Checks station coverage, connection integrity and distance accuracy.

    Attributes:
        network: the ``SubwayNetwork`` under check.
        errors: list of error messages from the last run.
        warnings: list of warning messages from the last run.
        lastCheckResult: summary string of the last run.
    """

    def __init__(self, network):
        self.network = network
        self.errors = []
        self.warnings = []
        self.lastCheckResult = ""

    @property
    def last_check_result(self):
        return self.lastCheckResult

    def run_all_checks(self):
        """Run every check and return True if no errors were found."""
        self.errors = []
        self.warnings = []
        self.check_station_coverage()
        self.check_connections()
        self.check_distances()
        passed = not self.errors
        if passed:
            self.lastCheckResult = "PASSED"
        else:
            self.lastCheckResult = f"FAILED ({len(self.errors)} error(s))"
        return passed

    def _name(self, number):
        return self.network.number_to_station.get(number, str(number))

    def check_station_coverage(self):
        """Verify that representative stations of main lines are present."""
        if not self.network.station_to_number:
            self.errors.append("No stations loaded")
            return
        for line, stations in REPRESENTATIVE_STATIONS.items():
            if line not in self.network.line_stations:
                self.errors.append(f"Main line '{line}' is missing from the data")
                continue
            for station in stations:
                if not self.network.has_station(station):
                    self.errors.append(f"Representative station '{station}' of {line} is missing")

    def check_connections(self):
        """Verify connection relationships between stations."""
        graph = self.network.graph
        vertices = graph.vertices()
        for number in vertices:
            if not graph.neighbors(number):
                self.errors.append(f"Station '{self._name(number)}' has no connections")
            if not graph.get_station_lines(self._name(number)):
                self.warnings.append(f"Station '{self._name(number)}' has no line information")

        for edge in graph.edges():
            for endpoint in (edge.source, edge.dest):
                name = self._name(endpoint)
                if edge.line not in graph.get_station_lines(name):
                    self.errors.append(
                        f"Connection on '{edge.line}' touches '{name}', which is not served by that line")

        if vertices:
            seen = {vertices[0]}
            stack = [vertices[0]]
            while stack:
                current = stack.pop()
                for neighbor, _ in graph.neighbors(current):
                    if neighbor not in seen:
                        seen.add(neighbor)
                        stack.append(neighbor)
            unreachable = [self._name(v) for v in vertices if v not in seen]
            if unreachable:
                self.errors.append(
                    f"{len(unreachable)} station(s) not connected to the network: {', '.join(unreachable[:10])}")

    def check_distances(self):
        """Verify distance data between adjacent stations."""
        for edge in self.network.graph.edges():
            label = f"{self._name(edge.source)}-{self._name(edge.dest)} ({edge.line})"
            if not isinstance(edge.distance, (int, float)) or edge.distance <= 0:
                self.errors.append(f"Invalid distance {edge.distance!r} for {label}")
            elif edge.distance > MAX_REASONABLE_DISTANCE_M:
                self.warnings.append(f"Unusually long distance {edge.distance} m for {label}")

    def report(self):
        """Return a human-readable report of the last check run."""
        lines = ["Data integrity check"]
        lines.append(f"Stations: {self.network.station_count}")
        lines.append(f"Connections: {self.network.connection_count}")
        lines.append(f"Lines: {len(self.network.line_stations)}")
        lines.append(f"Result: {self.lastCheckResult or 'NOT RUN'}")
        if self.errors:
            lines.append("Errors:")
            lines.extend(f"  - {message}" for message in self.errors)
        if self.warnings:
            lines.append("Warnings:")
            lines.extend(f"  - {message}" for message in self.warnings)
        return "\n".join(lines)
