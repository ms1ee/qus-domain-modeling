"""Data integrity checks for the subway dataset (triggered by --check_data)."""

from collections import deque

from .network import clean_name, normalize_name

# Main lines that must be represented in the dataset (coverage check).
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations that must exist in the dataset (adjust to dataset naming).
REPRESENTATIVE_STATIONS = ("西直门", "国贸", "东直门", "复兴门")

# Plausible distance range (meters) between adjacent stations (accuracy check).
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks over the raw dataset."""

    def __init__(self):
        self.last_check_passed = False
        self.errors = []
        self.warnings = []

    def check(self, data):
        """Run all checks. Returns True if no errors were found."""
        self.errors = []
        self.warnings = []

        stations = data.get("stations") if isinstance(data, dict) else None
        connections = data.get("connections") if isinstance(data, dict) else None
        if not isinstance(stations, list):
            self.errors.append("'stations' must be a list")
            stations = []
        if not isinstance(connections, list):
            self.errors.append("'connections' must be a list")
            connections = []

        # ---- station data ----
        lines_by_station = {}
        for index, entry in enumerate(stations):
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) \
                    or not entry["name"].strip():
                self.errors.append(f"Station entry #{index} has no valid name")
                continue
            name = clean_name(entry["name"])
            if name in lines_by_station:
                self.errors.append(f"Duplicate station name '{name}'")
                continue
            lines = entry.get("lines")
            if not isinstance(lines, list) or not lines:
                self.errors.append(f"Station '{name}' has no line information")
                lines = []
            lines_by_station[name] = {str(line) for line in lines}

        # ---- coverage ----
        all_lines = set()
        for line_set in lines_by_station.values():
            all_lines |= line_set
        normalized_lines = {normalize_name(line) for line in all_lines}
        for required in REQUIRED_LINES:
            if normalize_name(required) not in normalized_lines:
                self.warnings.append(f"Main line '{required}' is not covered by the dataset")
        for representative in REPRESENTATIVE_STATIONS:
            if representative not in lines_by_station:
                self.errors.append(f"Representative station '{representative}' is missing")

        # ---- connections ----
        adjacency = {name: set() for name in lines_by_station}
        seen_pairs = set()
        for index, conn in enumerate(connections):
            if not isinstance(conn, dict):
                self.errors.append(f"Connection #{index} is not an object")
                continue
            source = conn.get("source")
            dest = conn.get("dest")
            distance = conn.get("distance")
            line = conn.get("line")
            label = f"Connection #{index} ({source} - {dest})"
            valid = True
            for role, station in (("source", source), ("dest", dest)):
                if not isinstance(station, str) or station not in lines_by_station:
                    self.errors.append(f"{label}: {role} station '{station}' is not defined")
                    valid = False
            if valid and source == dest:
                self.errors.append(f"{label}: self-loop connection")
                valid = False
            if not _is_number(distance) or distance <= 0:
                self.errors.append(f"{label}: distance must be a positive number")
                valid = False
            elif isinstance(distance, float) and not distance.is_integer():
                self.warnings.append(f"{label}: distance {distance} is not an integer")
            if _is_number(distance) and distance > 0 and not (
                    MIN_PLAUSIBLE_DISTANCE <= distance <= MAX_PLAUSIBLE_DISTANCE):
                self.warnings.append(
                    f"{label}: distance {distance} m is outside the plausible range "
                    f"[{MIN_PLAUSIBLE_DISTANCE}, {MAX_PLAUSIBLE_DISTANCE}]")
            if valid:
                if not isinstance(line, str) or line not in lines_by_station[source] \
                        or line not in lines_by_station[dest]:
                    self.errors.append(
                        f"{label}: line '{line}' is not served by both stations")
                pair = (tuple(sorted((source, dest))), line)
                if pair in seen_pairs:
                    self.warnings.append(f"{label}: duplicate connection on line '{line}'")
                seen_pairs.add(pair)
                adjacency[source].add(dest)
                adjacency[dest].add(source)

        # ---- connectivity ----
        if adjacency:
            start = next(iter(adjacency))
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbour in adjacency[current]:
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
            for name in adjacency:
                if name not in visited:
                    self.errors.append(f"Station '{name}' is not connected to the network")

        self.last_check_passed = not self.errors
        return self.last_check_passed

    def report(self):
        """Return a human-readable summary of the last check."""
        lines = ["Data integrity check: " + ("PASSED" if self.last_check_passed else "FAILED")]
        if self.errors:
            lines.append(f"Errors ({len(self.errors)}):")
            lines.extend(f"  - {msg}" for msg in self.errors)
        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            lines.extend(f"  - {msg}" for msg in self.warnings)
        if not self.errors and not self.warnings:
            lines.append("No problems found.")
        return "\n".join(lines)
