"""Data integrity checks for the subway dataset (triggered by --check_data)."""

try:
    from .data_loader import DataLoadError, validate_structure
    from .network import normalize_name
except ImportError:  # executed when src/ is on sys.path directly
    from data_loader import DataLoadError, validate_structure
    from network import normalize_name

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# One representative station that must exist and serve each checked line.
REPRESENTATIVE_STATIONS = {
    "Line 1": "Pingguoyuan",
    "Line 2": "Xizhimen",
    "Line 4": "Beijing South Railway Station",
    "Line 5": "Songjiazhuang",
    "Line 6": "Nanluoguxiang",
    "Line 13": "Huilongguan",
}

MIN_DISTANCE_M = 50
MAX_DISTANCE_M = 10000


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks over the raw dataset."""

    def __init__(self, data):
        self.data = data
        self.errors = []
        self.warnings = []
        self.passed = False

    def run(self) -> bool:
        """Execute all checks. Returns True when no errors were found."""
        self.errors = []
        self.warnings = []
        try:
            validate_structure(self.data)
        except DataLoadError as exc:
            self.errors.append(f"Structure: {exc}")
            self.passed = False
            return False

        stations = self._station_map()
        self._check_station_coverage(stations)
        connections = self._check_connections(stations)
        self._check_isolated_stations(stations, connections)
        self.passed = not self.errors
        return self.passed

    def _station_map(self):
        """Map normalised station name -> set of lines serving it."""
        stations = {}
        for entry in self.data["stations"]:
            name = normalize_name(entry["name"])
            if name in stations:
                self.warnings.append(f"Station '{name}' is listed more than once")
            stations.setdefault(name, set()).update(entry.get("lines", []))
        return stations

    def _check_station_coverage(self, stations):
        served = set()
        for lines in stations.values():
            served.update(lines)
        for line in MAIN_LINES:
            if line not in served:
                self.errors.append(f"Coverage: main line '{line}' has no stations")
        for line, station in REPRESENTATIVE_STATIONS.items():
            if station not in stations:
                self.errors.append(f"Coverage: representative station '{station}' missing")
            elif line not in stations[station]:
                self.errors.append(f"Coverage: station '{station}' does not serve '{line}'")

    def _check_connections(self, stations):
        normalized = []
        seen = {}
        for index, conn in enumerate(self.data["connections"]):
            source = normalize_name(conn["source"])
            dest = normalize_name(conn["dest"])
            line = str(conn["line"]).strip()
            distance = conn["distance"]
            label = f"Connection #{index} ({source} -> {dest}, {line})"

            if source not in stations:
                self.errors.append(f"Integrity: {label} references unknown source station")
            if dest not in stations:
                self.errors.append(f"Integrity: {label} references unknown destination station")
            if source in stations and line not in stations[source]:
                self.errors.append(f"Integrity: {label} source does not serve line '{line}'")
            if dest in stations and line not in stations[dest]:
                self.errors.append(f"Integrity: {label} destination does not serve line '{line}'")
            if source == dest:
                self.errors.append(f"Integrity: {label} is a self-loop")

            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.errors.append(f"Accuracy: {label} distance is not a number")
            elif distance <= 0 or distance < MIN_DISTANCE_M or distance > MAX_DISTANCE_M:
                self.errors.append(
                    f"Accuracy: {label} distance {distance} m is outside "
                    f"[{MIN_DISTANCE_M}, {MAX_DISTANCE_M}] m")

            key = (source, dest, line)
            if key in seen:
                self.warnings.append(f"Integrity: duplicate connection {label}")
            seen[key] = distance
            normalized.append((source, dest, line, distance))

        for source, dest, line, distance in normalized:
            reverse = seen.get((dest, source, line))
            if reverse is None:
                self.warnings.append(f"Integrity: no reverse connection for {source} -> {dest} ({line})")
            elif reverse != distance:
                self.errors.append(
                    f"Accuracy: {source} <-> {dest} ({line}) distances differ: "
                    f"{distance} m vs {reverse} m")
        return normalized

    def _check_isolated_stations(self, stations, connections):
        connected = set()
        for source, dest, _, _ in connections:
            connected.add(source)
            connected.add(dest)
        for name in stations:
            if name not in connected:
                self.warnings.append(f"Integrity: station '{name}' has no connections")

    def summary(self) -> str:
        """Human-readable report of the last run."""
        status = "PASSED" if self.passed else "FAILED"
        lines = [f"Data integrity check: {status}",
                 f"Errors: {len(self.errors)}, warnings: {len(self.warnings)}"]
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN]  {message}")
        return "\n".join(lines)


def run_integrity_check(data):
    """Convenience wrapper: run all checks and return the checker."""
    checker = DataIntegrityChecker(data)
    checker.run()
    return checker
