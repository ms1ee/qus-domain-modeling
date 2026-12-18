"""Data integrity checking for the subway dataset."""

from collections import deque

REQUIRED_MAIN_LINES = (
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

MIN_STATIONS_PER_MAIN_LINE = 2
MAX_REASONABLE_DISTANCE_M = 10000


def _normalize(text):
    """Normalize a name for case-insensitive, whitespace-insensitive comparison."""
    return " ".join(str(text).split()).lower()


class DataIntegrityChecker:
    """Runs coverage, connection, distance and connectivity checks.

    Attributes:
        errors: List of error messages from the last check.
        warnings: List of warning messages from the last check.
        last_check_passed: True when the last check produced no errors.
    """

    def __init__(self, data, network):
        """Create a checker.

        Args:
            data: Raw dataset dictionary.
            network: The SubwayNetwork built from ``data``.
        """
        self._data = data
        self._network = network
        self.errors = []
        self.warnings = []
        self.last_check_passed = False

    def check(self):
        """Run all checks and return True if no errors were found."""
        self.errors = []
        self.warnings = []
        self._check_station_coverage()
        self._check_connections()
        self._check_distances()
        self._check_connectivity()
        self.last_check_passed = not self.errors
        return self.last_check_passed

    def _check_station_coverage(self):
        """Verify that the representative main lines are present with stations."""
        available = {_normalize(line): line for line in self._network.lines()}
        for required in REQUIRED_MAIN_LINES:
            key = _normalize(required)
            if key not in available:
                self.errors.append(f"Main line '{required}' is not present in the dataset")
                continue
            count = len(self._network.line_stations.get(available[key], []))
            if count < MIN_STATIONS_PER_MAIN_LINE:
                self.warnings.append(f"Main line '{required}' has only {count} station(s)")
        for name in self._network.station_names():
            if not self._network.lines_of(name):
                self.warnings.append(f"Station '{name}' is not assigned to any line")

    def _check_connections(self):
        """Check connection records for missing fields, self-loops and duplicates."""
        declared = {}
        for record in self._data.get("stations", []):
            if isinstance(record, dict) and "name" in record:
                declared[record["name"]] = set(record.get("lines", []))

        seen = set()
        for index, record in enumerate(self._data.get("connections", [])):
            if not isinstance(record, dict):
                self.errors.append(f"Connection #{index} is not an object")
                continue
            missing = [key for key in ("source", "dest", "distance", "line") if key not in record]
            if missing:
                self.errors.append(f"Connection #{index} is missing fields: {', '.join(missing)}")
                continue
            source, dest, line = record["source"], record["dest"], record["line"]
            if source == dest:
                self.errors.append(f"Connection #{index} is a self-loop at '{source}'")
                continue
            for name in (source, dest):
                if name not in declared:
                    self.warnings.append(f"Station '{name}' in connection #{index} is not declared")
                elif line not in declared[name]:
                    self.warnings.append(f"Station '{name}' is not listed on line '{line}'")
            key = (frozenset((source, dest)), line)
            if key in seen:
                self.errors.append(f"Duplicate connection between '{source}' and '{dest}' on '{line}'")
            seen.add(key)

    def _check_distances(self):
        """Check that each connection distance is a positive, plausible number of meters."""
        for index, record in enumerate(self._data.get("connections", [])):
            if not isinstance(record, dict) or "distance" not in record:
                continue
            distance = record["distance"]
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.errors.append(f"Connection #{index} has a non-numeric distance: {distance!r}")
            elif distance <= 0:
                self.errors.append(f"Connection #{index} has a non-positive distance: {distance}")
            elif distance > MAX_REASONABLE_DISTANCE_M:
                self.warnings.append(
                    f"Connection #{index} distance {distance} m exceeds {MAX_REASONABLE_DISTANCE_M} m"
                )

    def _check_connectivity(self):
        """Verify that every station is reachable from every other station."""
        graph = self._network.graph
        vertices = graph.vertices()
        if not vertices:
            self.errors.append("The network contains no stations")
            return
        for vertex in vertices:
            if not graph.adj(vertex):
                self.warnings.append(f"Station '{self._network.name_of(vertex)}' has no connections")

        start = vertices[0]
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for edge in graph.adj(current):
                neighbour = edge.other(current)
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
        unreached = [self._network.name_of(v) for v in vertices if v not in visited]
        if unreached:
            self.errors.append(
                f"{len(unreached)} station(s) are not connected to the network: {', '.join(unreached[:10])}"
            )

    def report_lines(self):
        """Return a printable list of lines describing the last check result."""
        lines = []
        for message in self.errors:
            lines.append(f"ERROR: {message}")
        for message in self.warnings:
            lines.append(f"WARNING: {message}")
        lines.append("Data integrity check PASSED" if self.last_check_passed else "Data integrity check FAILED")
        return lines
