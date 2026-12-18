"""Data integrity checks for the subway network dataset.

Checks performed:
    * station data coverage of the main lines,
    * integrity of connection records (endpoints, lines, duplicates, self-loops),
    * accuracy of distance values (type, positive, plausible range, consistency),
    * connectivity of the network graph.
"""

from collections import deque

from models import normalize_name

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

MIN_DISTANCE_M = 50
MAX_DISTANCE_M = 10000


class DataIntegrityChecker:
    """Runs the data integrity checks against a ``DataManager``.

    Attributes:
        passed: True when no error was found by the last ``run``.
        error_messages: List of error descriptions.
        warnings: List of non-fatal warnings.
    """

    def __init__(self, data_manager):
        self.data_manager = data_manager
        self.passed = True
        self.error_messages = []
        self.warnings = []

    def run(self):
        """Execute all checks and return True if the data passed."""
        self.error_messages = []
        self.warnings = []
        data = self.data_manager.data
        self._check_station_coverage(data)
        self._check_connections(data)
        self._check_distances(data)
        self._check_connectivity()
        self.passed = not self.error_messages
        return self.passed

    def _check_station_coverage(self, data):
        stations = data.get("stations", [])
        if not stations:
            self.error_messages.append("Station data is empty")
            return

        seen = set()
        for entry in stations:
            key = normalize_name(entry.get("name"))
            if key in seen:
                self.error_messages.append(f"Duplicate station entry: '{entry.get('name')}'")
            seen.add(key)

        covered = set()
        for entry in stations:
            for line in entry.get("lines", []):
                covered.add(normalize_name(line))
        for connection in data.get("connections", []):
            covered.add(normalize_name(connection.get("line")))

        for line in REQUIRED_MAIN_LINES:
            if normalize_name(line) not in covered:
                self.error_messages.append(f"Main line '{line}' is not covered by station data")

    def _check_connections(self, data):
        stations = data.get("stations", [])
        station_lines = {entry["name"]: set(entry.get("lines", [])) for entry in stations}
        seen_keys = set()
        for index, connection in enumerate(data.get("connections", [])):
            missing = [key for key in ("source", "dest", "distance", "line") if key not in connection]
            if missing:
                self.error_messages.append(f"Connection #{index} is missing fields: {', '.join(missing)}")
                continue
            source = connection["source"]
            dest = connection["dest"]
            line = connection["line"]
            if source not in station_lines:
                self.error_messages.append(f"Connection #{index}: unknown station '{source}'")
            if dest not in station_lines:
                self.error_messages.append(f"Connection #{index}: unknown station '{dest}'")
            if source == dest:
                self.error_messages.append(f"Connection #{index}: station '{source}' connects to itself")
                continue
            for endpoint in (source, dest):
                if endpoint in station_lines and line not in station_lines[endpoint]:
                    self.warnings.append(f"Station '{endpoint}' is not listed as serving line '{line}'")
            key = (frozenset((source, dest)), normalize_name(line))
            if key in seen_keys:
                self.warnings.append(f"Duplicate connection '{source}' - '{dest}' on '{line}'")
            seen_keys.add(key)

    def _check_distances(self, data):
        pair_distance = {}
        for index, connection in enumerate(data.get("connections", [])):
            distance = connection.get("distance")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.error_messages.append(f"Connection #{index}: distance must be numeric")
                continue
            if distance < MIN_DISTANCE_M or distance > MAX_DISTANCE_M:
                self.error_messages.append(
                    f"Connection #{index}: distance {distance} m is outside the plausible range "
                    f"[{MIN_DISTANCE_M}, {MAX_DISTANCE_M}] m"
                )
                continue
            pair = frozenset((connection.get("source"), connection.get("dest")))
            if pair in pair_distance and pair_distance[pair] != distance:
                self.warnings.append(
                    f"Inconsistent distances between '{connection.get('source')}' and "
                    f"'{connection.get('dest')}': {pair_distance[pair]} m vs {distance} m"
                )
            pair_distance.setdefault(pair, distance)

    def _check_connectivity(self):
        graph = self.data_manager.graph
        if not graph.adj:
            self.error_messages.append("Network graph has no stations")
            return
        start = next(iter(graph.adj))
        seen = {start}
        queue = deque([start])
        while queue:
            vertex = queue.popleft()
            for edge in graph.neighbors(vertex):
                other = edge.other(vertex)
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        for vertex in graph.adj:
            if vertex not in seen:
                name = self.data_manager.name_of(vertex)
                self.error_messages.append(f"Station '{name}' is not connected to the network")

    def report_text(self):
        """Return a human-readable summary of the last check run."""
        lines = []
        lines.append("Data integrity check: " + ("PASSED" if self.passed else "FAILED"))
        if self.error_messages:
            lines.append(f"Errors ({len(self.error_messages)}):")
            lines.extend(f"  - {message}" for message in self.error_messages)
        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            lines.extend(f"  - {message}" for message in self.warnings)
        return "\n".join(lines)
