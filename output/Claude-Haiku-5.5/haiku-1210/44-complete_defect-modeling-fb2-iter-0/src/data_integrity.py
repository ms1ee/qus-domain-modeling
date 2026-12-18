"""Data integrity checks for the subway dataset (used by ``--check_data``)."""

from collections import deque

from data_manager import DataManager

REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000
MIN_STATIONS_PER_MAIN_LINE = 2


class DataIntegrityChecker:
    """Validates station coverage, connection integrity and distance accuracy.

    Attributes:
        data_manager: The ``DataManager`` whose data is checked.
        errors: Error messages found by the last check.
        warnings: Non-fatal warnings found by the last check.
        last_check_passed: Result of the last check.
    """

    def __init__(self, data_manager: DataManager) -> None:
        self.data_manager = data_manager
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.last_check_passed: bool = False

    def check(self) -> bool:
        """Run all checks and return True if no errors were found."""
        self.errors = []
        self.warnings = []
        data = self.data_manager.data
        stations = data.get("stations", [])
        connections = data.get("connections", [])

        self._check_station_data(stations)
        self._check_connections(stations, connections)
        self._check_distances(connections)
        self._check_main_line_coverage(stations, connections)
        self._check_connectivity(stations, connections)

        self.last_check_passed = not self.errors
        return self.last_check_passed

    def report(self) -> str:
        """Return a human-readable summary of the last check."""
        lines = ["Data integrity check"]
        lines.append("Result: PASSED" if self.last_check_passed else "Result: FAILED")
        lines.append(f"Errors: {len(self.errors)}")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for message in self.warnings:
            lines.append(f"  [WARN] {message}")
        return "\n".join(lines)

    # ----- individual checks -----------------------------------------------
    def _check_station_data(self, stations) -> None:
        seen = set()
        for entry in stations:
            name = str(entry.get("name", "")).strip()
            if not name:
                self.errors.append("station entry without a name")
                continue
            if name in seen:
                self.errors.append(f"duplicate station '{name}'")
            seen.add(name)
            if not entry.get("lines"):
                self.errors.append(f"station '{name}' has no lines")

    def _station_line_map(self, stations) -> dict:
        mapping: dict[str, set] = {}
        for entry in stations:
            name = str(entry.get("name", "")).strip()
            mapping.setdefault(name, set()).update(entry.get("lines", []))
        return mapping

    def _check_connections(self, stations, connections) -> None:
        line_map = self._station_line_map(stations)
        for idx, conn in enumerate(connections):
            for field_name in ("source", "dest", "distance", "line"):
                if field_name not in conn:
                    self.errors.append(f"connection #{idx} is missing '{field_name}'")
            if not all(key in conn for key in ("source", "dest", "line")):
                continue
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = conn["line"]
            if src == dst:
                self.errors.append(f"connection #{idx} links station '{src}' to itself")
            for name in (src, dst):
                if name not in line_map:
                    self.errors.append(f"connection references unknown station '{name}'")
                elif line not in line_map[name]:
                    self.errors.append(f"station '{name}' is not listed on line '{line}'")

    def _check_distances(self, connections) -> None:
        recorded: dict[tuple, float] = {}
        for idx, conn in enumerate(connections):
            if "distance" not in conn or "source" not in conn or "dest" not in conn:
                continue
            distance = conn["distance"]
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.errors.append(f"connection #{idx} has a non-numeric distance")
                continue
            if distance <= 0:
                self.errors.append(
                    f"connection {conn['source']}-{conn['dest']} has non-positive distance {distance}"
                )
                continue
            if not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
                self.warnings.append(
                    f"connection {conn['source']}-{conn['dest']} distance {distance} m is unusual"
                )
            key = (frozenset((str(conn["source"]).strip(), str(conn["dest"]).strip())),
                   conn.get("line"))
            if key in recorded and recorded[key] != distance:
                self.errors.append(
                    f"conflicting distances for {conn['source']}-{conn['dest']} on {conn.get('line')}"
                )
            recorded.setdefault(key, distance)

    def _check_main_line_coverage(self, stations, connections) -> None:
        line_map = self._station_line_map(stations)
        for line in REQUIRED_MAIN_LINES:
            stations_on_line = [name for name, lines in line_map.items() if line in lines]
            conn_count = sum(1 for conn in connections if conn.get("line") == line)
            if len(stations_on_line) < MIN_STATIONS_PER_MAIN_LINE:
                self.errors.append(f"main line '{line}' has insufficient station coverage")
            if conn_count == 0:
                self.errors.append(f"main line '{line}' has no connections")

    def _check_connectivity(self, stations, connections) -> None:
        all_names = list(self._station_line_map(stations).keys())
        adjacency: dict[str, set] = {name: set() for name in all_names}
        for conn in connections:
            if "source" not in conn or "dest" not in conn:
                continue
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            adjacency.setdefault(src, set()).add(dst)
            adjacency.setdefault(dst, set()).add(src)
        if not adjacency:
            self.errors.append("network contains no stations")
            return
        start = next(iter(adjacency))
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in adjacency.get(current, ()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        unreachable = sorted(set(adjacency) - visited)
        if unreachable:
            sample = ", ".join(unreachable[:5])
            self.errors.append(f"{len(unreachable)} station(s) unreachable from the network: {sample}")
