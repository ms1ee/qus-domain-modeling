"""
Data integrity checks for the subway dataset and graph.

Checks:
    coverage    -- required main lines are present; every station has a line
    connections -- connections reference known stations, use served lines,
                   have no duplicates, and the network is connected
    distances   -- distances are positive numbers within a plausible range
"""

from collections import deque


REQUIRED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

MIN_DISTANCE_M = 0
MAX_DISTANCE_M = 10000  # distances between adjacent stations rarely exceed this


class DataIntegrityChecker:
    """Validate the subway dataset and the graph built from it.

    Attributes:
        coverage_valid, connection_valid, distance_valid: check results
        issues: dict category -> list of human-readable problem descriptions
    """

    def __init__(self, data, graph):
        self.data = data
        self.graph = graph
        self.coverage_valid = False
        self.connection_valid = False
        self.distance_valid = False
        self.issues = {"coverage": [], "connection": [], "distance": []}

    def check_all(self):
        """Run all checks and return True when no problem was found."""
        self.check_coverage()
        self.check_connections()
        self.check_distances()
        return self.is_valid

    @property
    def is_valid(self):
        return self.coverage_valid and self.connection_valid and self.distance_valid

    def check_coverage(self):
        self.issues["coverage"] = []
        stations = self.data.get("stations", [])
        if not stations:
            self.issues["coverage"].append("No stations defined in the dataset")

        known_lines = set()
        for station in stations:
            lines = station.get("lines", [])
            if not lines:
                self.issues["coverage"].append(
                    f"Station '{station.get('name')}' is not assigned to any line"
                )
            known_lines.update(lines)
        for conn in self.data.get("connections", []):
            if "line" in conn:
                known_lines.add(conn["line"])

        for line in REQUIRED_MAIN_LINES:
            if line not in known_lines:
                self.issues["coverage"].append(f"Main line '{line}' is missing")

        self.coverage_valid = not self.issues["coverage"]
        return self.coverage_valid

    def check_connections(self):
        self.issues["connection"] = []
        station_lines = {
            s.get("name"): set(s.get("lines", []))
            for s in self.data.get("stations", [])
        }
        seen = set()
        for index, conn in enumerate(self.data.get("connections", [])):
            label = f"connection #{index}"
            for key in ("source", "dest", "distance", "line"):
                if key not in conn:
                    self.issues["connection"].append(f"{label} is missing field '{key}'")
            source = conn.get("source")
            dest = conn.get("dest")
            line = conn.get("line")
            if source not in station_lines:
                self.issues["connection"].append(f"{label} references unknown station '{source}'")
            if dest not in station_lines:
                self.issues["connection"].append(f"{label} references unknown station '{dest}'")
            if source in station_lines and line not in station_lines[source]:
                self.issues["connection"].append(
                    f"{label}: station '{source}' is not served by line '{line}'"
                )
            if dest in station_lines and line not in station_lines[dest]:
                self.issues["connection"].append(
                    f"{label}: station '{dest}' is not served by line '{line}'"
                )
            key = (frozenset((source, dest)), line)
            if key in seen:
                self.issues["connection"].append(
                    f"{label} duplicates an existing connection {source} - {dest} ({line})"
                )
            seen.add(key)

        self._check_connectivity()
        self.connection_valid = not self.issues["connection"]
        return self.connection_valid

    def _check_connectivity(self):
        graph = self.graph
        if graph.station_count == 0:
            return
        for name, number in graph.station_to_number.items():
            if not graph.neighbors(number):
                self.issues["connection"].append(f"Station '{name}' has no connections")

        start = next(iter(graph.adj))
        visited = {start}
        queue = deque([start])
        while queue:
            vertex = queue.popleft()
            for edge in graph.neighbors(vertex):
                nxt = edge.other(vertex)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        unreachable = [
            graph.number_to_station.get(v, str(v))
            for v in graph.adj if v not in visited
        ]
        if unreachable:
            self.issues["connection"].append(
                "Network is disconnected; unreachable stations: " + ", ".join(unreachable)
            )

    def check_distances(self):
        self.issues["distance"] = []
        for index, conn in enumerate(self.data.get("connections", [])):
            label = f"connection #{index}"
            distance = conn.get("distance")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.issues["distance"].append(f"{label} has a non-numeric distance {distance!r}")
                continue
            if distance <= MIN_DISTANCE_M:
                self.issues["distance"].append(f"{label} has a non-positive distance {distance}")
            elif distance > MAX_DISTANCE_M:
                self.issues["distance"].append(
                    f"{label} has an implausibly large distance {distance} m"
                )
        self.distance_valid = not self.issues["distance"]
        return self.distance_valid

    def report_text(self):
        """Return a printable summary of all check results."""
        lines = ["Data integrity check report", "-" * 40]
        for name, valid in (
            ("Coverage", self.coverage_valid),
            ("Connections", self.connection_valid),
            ("Distances", self.distance_valid),
        ):
            lines.append(f"{name}: {'OK' if valid else 'FAILED'}")
        for category, problems in self.issues.items():
            for problem in problems:
                lines.append(f"[{category}] {problem}")
        lines.append("-" * 40)
        lines.append(f"Overall: {'PASSED' if self.is_valid else 'FAILED'}")
        return "\n".join(lines)
