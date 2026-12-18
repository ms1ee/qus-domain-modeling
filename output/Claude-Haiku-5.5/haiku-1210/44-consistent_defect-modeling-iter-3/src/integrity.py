"""
Data integrity checks for the subway dataset.

Checks performed:
    * station data: unique names, non-empty line lists;
    * coverage: each main line listed in the PRD has stations in the dataset;
    * connections: endpoints exist and the line is served by both stations;
    * distances: positive, realistic segment lengths;
    * connectivity: every station is reachable from the first station.
"""

from collections import deque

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

# Upper bound for a single inter-station segment; longer values are flagged.
MAX_SEGMENT_DISTANCE_M = 6000


class IntegrityChecker:
    """Runs integrity checks against a raw dataset dictionary.

    Attributes:
        last_check_passed: Result of the most recent ``run`` call.
        errors: Error messages from the most recent run.
        warnings: Warning messages from the most recent run.
    """

    def __init__(self, data):
        self.data = data
        self.errors = []
        self.warnings = []
        self.last_check_passed = False

    def run(self):
        """Execute all checks.

        Returns:
            bool: True if no errors were found.
        """
        self.errors = []
        self.warnings = []
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])

        self._check_station_data(stations)
        self._check_line_coverage(stations)
        self._check_connections(stations, connections)
        self._check_distances(connections)
        self._check_connectivity(stations, connections)

        self.last_check_passed = not self.errors
        return self.last_check_passed

    def _check_station_data(self, stations):
        """Validate station records."""
        seen = set()
        for station in stations:
            name = station.get("name")
            if not isinstance(name, str) or not name.strip():
                self.errors.append("A station record has an empty or invalid name")
                continue
            if name in seen:
                self.errors.append(f"Duplicate station name '{name}'")
            seen.add(name)
            lines = station.get("lines")
            if not isinstance(lines, list) or not lines:
                self.errors.append(f"Station '{name}' has no lines")
        if not stations:
            self.errors.append("Dataset contains no stations")

    def _check_line_coverage(self, stations):
        """Verify that representative main lines are present."""
        for line in REQUIRED_LINES:
            count = sum(1 for station in stations if line in station.get("lines", []))
            if count == 0:
                self.errors.append(f"Main line '{line}' has no stations in the dataset")
            elif count < 2:
                self.warnings.append(f"Main line '{line}' has only {count} station(s)")

    def _check_connections(self, stations, connections):
        """Validate connection endpoints and line membership."""
        line_map = {}
        for station in stations:
            line_map[station.get("name")] = set(station.get("lines", []))

        seen_pairs = {}
        for index, connection in enumerate(connections):
            source = connection.get("source")
            dest = connection.get("dest")
            line = connection.get("line")
            if source not in line_map:
                self.errors.append(f"Connection #{index} references unknown station '{source}'")
                continue
            if dest not in line_map:
                self.errors.append(f"Connection #{index} references unknown station '{dest}'")
                continue
            if line not in line_map[source] or line not in line_map[dest]:
                self.errors.append(
                    f"Connection {source}-{dest} on '{line}' is not served by both endpoints"
                )
            key = (frozenset((source, dest)), line)
            if key in seen_pairs and seen_pairs[key] != connection.get("distance"):
                self.warnings.append(
                    f"Inconsistent distances recorded for {source}-{dest} on '{line}'"
                )
            seen_pairs.setdefault(key, connection.get("distance"))

    def _check_distances(self, connections):
        """Validate distance values."""
        for index, connection in enumerate(connections):
            distance = connection.get("distance")
            label = f"{connection.get('source')}-{connection.get('dest')}"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.errors.append(f"Connection #{index} ({label}) has a non-numeric distance")
            elif distance <= 0:
                self.errors.append(f"Connection #{index} ({label}) has a non-positive distance")
            elif distance > MAX_SEGMENT_DISTANCE_M:
                self.warnings.append(
                    f"Connection #{index} ({label}) distance {distance} m is unusually large"
                )

    def _check_connectivity(self, stations, connections):
        """Verify that all stations are reachable from the first station."""
        names = [station.get("name") for station in stations if station.get("name")]
        if not names:
            return
        adjacency = {name: set() for name in names}
        for connection in connections:
            source = connection.get("source")
            dest = connection.get("dest")
            if source in adjacency and dest in adjacency:
                adjacency[source].add(dest)
                adjacency[dest].add(source)

        visited = {names[0]}
        queue = deque([names[0]])
        while queue:
            current = queue.popleft()
            for neighbour in adjacency[current]:
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)

        unreachable = [name for name in names if name not in visited]
        for name in unreachable:
            self.errors.append(f"Station '{name}' is not connected to the network")

    def summary(self):
        """Return a human-readable report of the last run."""
        lines = ["Data integrity check: " + ("PASSED" if self.last_check_passed else "FAILED")]
        for message in self.errors:
            lines.append(f"  ERROR: {message}")
        for message in self.warnings:
            lines.append(f"  WARNING: {message}")
        if not self.errors and not self.warnings:
            lines.append("  No issues found.")
        return "\n".join(lines)
