"""Data integrity checking and data update operations for the subway dataset."""

from typing import Any, Dict, List, Optional

# Main lines that must be represented in the network.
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

# Plausible range for a single inter-station distance, in meters.
MIN_SEGMENT_DISTANCE_M = 100
MAX_SEGMENT_DISTANCE_M = 10000


class DataIntegrityChecker:
    """Checks coverage, connection consistency and distance accuracy of the dataset."""

    def __init__(self, data: Dict[str, Any]) -> None:
        self.data = data
        self.is_coverage_valid = False
        self.is_connection_valid = False
        self.is_distance_valid = False
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def _station_names(self) -> set:
        return {str(station["name"]) for station in self.data.get("stations", [])}

    def _lines_in_data(self) -> set:
        lines = set()
        for station in self.data.get("stations", []):
            lines.update(station.get("lines", []))
        return lines

    def check_coverage(self) -> bool:
        """Verify that every main line is present and every station has a line."""
        lines = self._lines_in_data()
        missing = [line for line in REQUIRED_LINES if line not in lines]
        for line in missing:
            self.errors.append(f"Coverage: main line '{line}' is missing")
        for station in self.data.get("stations", []):
            if not station.get("lines"):
                self.warnings.append(f"Coverage: station '{station['name']}' has no line")
        self.is_coverage_valid = not missing
        return self.is_coverage_valid

    def check_connections(self) -> bool:
        """Verify that connections reference known stations and lines."""
        names = self._station_names()
        lines = self._lines_in_data()
        valid = True
        pairs = set()
        for conn in self.data.get("connections", []):
            source, dest, line = str(conn["source"]), str(conn["dest"]), str(conn["line"])
            if source not in names:
                self.errors.append(f"Connection: unknown source station '{source}'")
                valid = False
            if dest not in names:
                self.errors.append(f"Connection: unknown destination station '{dest}'")
                valid = False
            if line not in lines:
                self.errors.append(f"Connection: line '{line}' is not served by any station")
                valid = False
            if source == dest:
                self.errors.append(f"Connection: self loop at '{source}'")
                valid = False
            pairs.add((source, dest, line))
        for source, dest, line in sorted(pairs):
            if (dest, source, line) not in pairs:
                self.warnings.append(f"Connection: one-way connection {source} -> {dest} ({line})")
        self.is_connection_valid = valid
        return valid

    def check_distances(self) -> bool:
        """Verify that each distance is a positive, plausible number of meters."""
        valid = True
        for conn in self.data.get("connections", []):
            distance = conn.get("distance")
            label = f"{conn.get('source')} -> {conn.get('dest')}"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.errors.append(f"Distance: non-numeric distance for {label}")
                valid = False
            elif not MIN_SEGMENT_DISTANCE_M <= distance <= MAX_SEGMENT_DISTANCE_M:
                self.errors.append(
                    f"Distance: {distance} m for {label} is outside "
                    f"[{MIN_SEGMENT_DISTANCE_M}, {MAX_SEGMENT_DISTANCE_M}]"
                )
                valid = False
        self.is_distance_valid = valid
        return valid

    def check_all(self) -> bool:
        """Run all checks and return True if the dataset is valid."""
        self.errors = []
        self.warnings = []
        self.check_coverage()
        self.check_connections()
        self.check_distances()
        return self.is_coverage_valid and self.is_connection_valid and self.is_distance_valid

    def report(self) -> str:
        """Human-readable summary of the last check."""
        lines = [
            "Data integrity check",
            f"  Coverage:    {'OK' if self.is_coverage_valid else 'FAILED'}",
            f"  Connections: {'OK' if self.is_connection_valid else 'FAILED'}",
            f"  Distances:   {'OK' if self.is_distance_valid else 'FAILED'}",
        ]
        for message in self.errors:
            lines.append(f"  ERROR: {message}")
        for message in self.warnings:
            lines.append(f"  WARNING: {message}")
        return "\n".join(lines)


# ----- data update operations ------------------------------------------------

def find_station(data: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    """Return the station record with the given name, or None."""
    for station in data.get("stations", []):
        if station["name"] == name:
            return station
    return None


def _line_exists(data: Dict[str, Any], line_name: str) -> bool:
    for station in data.get("stations", []):
        if line_name in station.get("lines", []):
            return True
    return any(conn.get("line") == line_name for conn in data.get("connections", []))


def add_line(data: Dict[str, Any], line_name: str, station_names: List[str], distances_m: List[int]) -> None:
    """Add a new line with an ordered list of stations and distances between neighbors.

    Connections are added in both directions, since subway lines run both ways.
    """
    if not line_name.strip():
        raise ValueError("Line name must not be empty")
    if len(station_names) < 2:
        raise ValueError("A line needs at least two stations")
    if len(distances_m) != len(station_names) - 1:
        raise ValueError("Exactly one distance per adjacent station pair is required")
    if _line_exists(data, line_name):
        raise ValueError(f"Line '{line_name}' already exists")
    for distance in distances_m:
        if not MIN_SEGMENT_DISTANCE_M <= distance <= MAX_SEGMENT_DISTANCE_M:
            raise ValueError(f"Distance {distance} m is outside the plausible range")

    for name in station_names:
        station = find_station(data, name)
        if station is None:
            data["stations"].append({"name": name, "lines": [line_name]})
        elif line_name not in station.get("lines", []):
            station.setdefault("lines", []).append(line_name)

    for index, distance in enumerate(distances_m):
        source, dest = station_names[index], station_names[index + 1]
        data["connections"].append({"source": source, "dest": dest, "distance": int(distance), "line": line_name})
        data["connections"].append({"source": dest, "dest": source, "distance": int(distance), "line": line_name})


def modify_station(
    data: Dict[str, Any],
    old_name: str,
    new_name: Optional[str] = None,
    lines: Optional[List[str]] = None,
) -> None:
    """Rename a station and/or replace its lines, updating connection references."""
    station = find_station(data, old_name)
    if station is None:
        raise ValueError(f"Station '{old_name}' does not exist")
    if new_name and new_name != old_name:
        if find_station(data, new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")
        station["name"] = new_name
        for conn in data.get("connections", []):
            if conn["source"] == old_name:
                conn["source"] = new_name
            if conn["dest"] == old_name:
                conn["dest"] = new_name
    if lines is not None:
        station["lines"] = list(dict.fromkeys(lines))


def update_distance(
    data: Dict[str, Any],
    source: str,
    dest: str,
    distance_m: int,
    line: Optional[str] = None,
) -> int:
    """Update the distance between two adjacent stations in both directions.

    Returns the number of connection records updated.
    """
    if not MIN_SEGMENT_DISTANCE_M <= distance_m <= MAX_SEGMENT_DISTANCE_M:
        raise ValueError(f"Distance {distance_m} m is outside the plausible range")
    updated = 0
    for conn in data.get("connections", []):
        if line is not None and conn.get("line") != line:
            continue
        if (conn["source"], conn["dest"]) in ((source, dest), (dest, source)):
            conn["distance"] = int(distance_m)
            updated += 1
    if updated == 0:
        raise ValueError(f"No connection found between '{source}' and '{dest}'")
    return updated
