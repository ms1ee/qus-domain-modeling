"""Data integrity checks for the Beijing Subway dataset."""

from collections import defaultdict, deque

# Main lines that must be represented in the dataset.
EXPECTED_MAIN_LINES = (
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

# Distances outside this range (meters) are reported as suspicious warnings.
MIN_REASONABLE_DISTANCE_M = 50
MAX_REASONABLE_DISTANCE_M = 10000


class IntegrityChecker:
    """Validates station coverage, connection integrity and distance accuracy.

    Attributes:
        is_valid: True when no errors were found.
        errors: List of error messages.
        warnings: List of non-fatal warning messages.
    """

    def __init__(self, data, expected_lines=EXPECTED_MAIN_LINES):
        self.data = data
        self.expected_lines = tuple(expected_lines)
        self.errors = []
        self.warnings = []
        self.is_valid = False

    def run(self):
        """Run all checks and return True if the dataset is valid."""
        self.errors = []
        self.warnings = []
        if not isinstance(self.data, dict):
            self.errors.append("dataset root must be a JSON object")
            self.is_valid = False
            return False

        stations = self.data.get("stations")
        connections = self.data.get("connections")
        if not isinstance(stations, list):
            self.errors.append("'stations' must be a list")
        if not isinstance(connections, list):
            self.errors.append("'connections' must be a list")

        if not self.errors:
            self.check_station_coverage(stations, connections)
            self.check_connections(stations, connections)
            self.check_distances(connections)

        self.is_valid = not self.errors
        return self.is_valid

    def check_station_coverage(self, stations, connections):
        """Verify that representative stations of every main line are present."""
        names = []
        line_stations = defaultdict(set)
        for station in stations:
            if not isinstance(station, dict) or not isinstance(station.get("name"), str):
                self.errors.append(f"malformed station entry: {station!r}")
                continue
            names.append(station["name"])
            lines = station.get("lines", [])
            if not lines:
                self.warnings.append(f"station '{station['name']}' has no lines")
            for line in lines:
                line_stations[line].add(station["name"])

        duplicates = {name for name in names if names.count(name) > 1}
        for name in sorted(duplicates):
            self.errors.append(f"duplicate station name '{name}'")

        for conn in connections:
            if isinstance(conn, dict) and isinstance(conn.get("line"), str):
                line_stations.setdefault(conn["line"], set())

        for line in self.expected_lines:
            if line not in line_stations or not line_stations[line]:
                self.errors.append(f"main line '{line}' has no stations in the dataset")
            elif len(line_stations[line]) < 2:
                self.errors.append(f"main line '{line}' has fewer than 2 stations")

    def check_connections(self, stations, connections):
        """Verify connection endpoints, line consistency and network connectivity."""
        station_lines = {}
        for station in stations:
            if isinstance(station, dict) and isinstance(station.get("name"), str):
                station_lines[station["name"]] = set(station.get("lines", []))

        adjacency = defaultdict(set)
        seen_pairs = set()
        for index, conn in enumerate(connections):
            if not isinstance(conn, dict):
                self.errors.append(f"connection #{index} is malformed")
                continue
            source = conn.get("source")
            dest = conn.get("dest")
            line = conn.get("line")
            missing = [key for key in ("source", "dest", "distance", "line") if key not in conn]
            if missing:
                self.errors.append(f"connection #{index} is missing fields: {', '.join(missing)}")
                continue
            if source not in station_lines:
                self.errors.append(f"connection #{index} references unknown station '{source}'")
                continue
            if dest not in station_lines:
                self.errors.append(f"connection #{index} references unknown station '{dest}'")
                continue
            if source == dest:
                self.errors.append(f"connection #{index} links station '{source}' to itself")
                continue
            if line not in station_lines[source] or line not in station_lines[dest]:
                self.errors.append(
                    f"connection {source} - {dest} on '{line}' is inconsistent with station line data"
                )
            key = (min(source, dest), max(source, dest), line)
            if key in seen_pairs:
                self.warnings.append(f"duplicate connection {source} - {dest} on '{line}'")
            seen_pairs.add(key)
            adjacency[source].add(dest)
            adjacency[dest].add(source)

        isolated = [name for name in station_lines if not adjacency.get(name)]
        for name in isolated[:20]:
            self.warnings.append(f"station '{name}' has no connections")

        if station_lines:
            start = next(iter(station_lines))
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbour in adjacency.get(current, ()):
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
            unreachable = [name for name in station_lines if name not in visited]
            if unreachable:
                self.errors.append(
                    f"network is disconnected: {len(unreachable)} station(s) unreachable from '{start}'"
                )

    def check_distances(self, connections):
        """Verify that distances are positive integers within a plausible range."""
        for index, conn in enumerate(connections):
            if not isinstance(conn, dict) or "distance" not in conn:
                continue
            distance = conn["distance"]
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                self.errors.append(
                    f"connection #{index} has invalid distance {distance!r} (must be positive integer meters)"
                )
            elif not (MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M):
                self.warnings.append(
                    f"connection #{index} distance {distance} m is outside the expected range"
                )
