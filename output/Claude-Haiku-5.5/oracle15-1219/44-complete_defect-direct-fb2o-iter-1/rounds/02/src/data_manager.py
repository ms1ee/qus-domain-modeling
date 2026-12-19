"""
Data management for the subway dataset.

Provides:
    * integrity checks (station coverage, connection integrity, distance accuracy)
    * update operations (add lines, modify stations, update distances)
    * saving the modified dataset back to JSON
"""

import copy
import json

from data_loader import DATA_FILE_PATH


REQUIRED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Representative stations of main lines; missing ones are reported as warnings.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan"],
    "Line 2": ["Dongzhimen", "Qianmen"],
    "Line 4": ["Xizhimen"],
}

MIN_SEGMENT_DISTANCE_M = 1
SUSPICIOUS_SEGMENT_DISTANCE_M = 6000


# --------------------------------------------------------------- integrity checks

def check_station_coverage(data):
    """Check that main lines and representative stations are present.

    Returns:
        list[str]: issue messages (prefixed with ERROR or WARNING).
    """
    issues = []
    stations = data.get("stations", [])
    connections = data.get("connections", [])

    if not stations:
        issues.append("ERROR: no stations defined")

    lines_in_connections = {c.get("line") for c in connections}
    lines_in_stations = {ln for s in stations for ln in s.get("lines", [])}
    for line in REQUIRED_MAIN_LINES:
        if line not in lines_in_connections and line not in lines_in_stations:
            issues.append(f"ERROR: main line '{line}' is missing from the network")

    names = {s.get("name") for s in stations}
    for line, reps in REPRESENTATIVE_STATIONS.items():
        for name in reps:
            if name not in names:
                issues.append(f"WARNING: representative station '{name}' of {line} not found")
    return issues


def check_connection_integrity(data):
    """Check that connections reference known stations and are consistent.

    Returns:
        list[str]: issue messages.
    """
    issues = []
    stations = data.get("stations", [])
    connections = data.get("connections", [])

    station_lines = {}
    for s in stations:
        station_lines.setdefault(s.get("name"), set()).update(s.get("lines", []))

    seen = set()
    connected = set()
    for idx, conn in enumerate(connections):
        src = conn.get("source")
        dst = conn.get("dest")
        line = conn.get("line")
        label = f"connection #{idx} ({src} - {dst}, {line})"

        if src not in station_lines:
            issues.append(f"ERROR: {label}: unknown source station")
        if dst not in station_lines:
            issues.append(f"ERROR: {label}: unknown destination station")
        if src == dst:
            issues.append(f"ERROR: {label}: station connected to itself")

        key = (line, frozenset((src, dst)))
        if key in seen:
            issues.append(f"WARNING: {label}: duplicate connection")
        seen.add(key)

        for st in (src, dst):
            if st in station_lines and line not in station_lines[st]:
                issues.append(f"WARNING: {label}: station '{st}' is not registered on line '{line}'")

        connected.add(src)
        connected.add(dst)

    for name in station_lines:
        if name not in connected:
            issues.append(f"WARNING: station '{name}' has no connections")
    return issues


def check_distance_accuracy(data):
    """Check that every connection distance is a plausible positive integer.

    Returns:
        list[str]: issue messages.
    """
    issues = []
    for idx, conn in enumerate(data.get("connections", [])):
        label = f"connection #{idx} ({conn.get('source')} - {conn.get('dest')})"
        d = conn.get("distance")
        if not isinstance(d, int) or isinstance(d, bool):
            issues.append(f"ERROR: {label}: distance must be an integer number of meters")
            continue
        if d < MIN_SEGMENT_DISTANCE_M:
            issues.append(f"ERROR: {label}: distance must be positive")
        elif d > SUSPICIOUS_SEGMENT_DISTANCE_M:
            issues.append(f"WARNING: {label}: distance {d} m is unusually long")
    return issues


def run_integrity_check(data):
    """Run all integrity checks.

    Returns:
        list[str]: all issue messages; an empty list means the data passed.
    """
    issues = []
    issues.extend(check_station_coverage(data))
    issues.extend(check_connection_integrity(data))
    issues.extend(check_distance_accuracy(data))
    return issues


# ------------------------------------------------------------------ data updates

class SubwayDataManager:
    """Mutable wrapper around the subway dataset supporting update operations.

    The wrapped data is a deep copy, so the original dictionary is untouched
    until ``save`` is called.
    """

    def __init__(self, data):
        if "stations" not in data or "connections" not in data:
            raise ValueError("data must contain 'stations' and 'connections'")
        self.data = copy.deepcopy(data)

    def find_station(self, name):
        """Return the station record with ``name`` or None."""
        for st in self.data["stations"]:
            if st["name"] == name:
                return st
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line through ``station_names`` with segment ``distances`` (meters).

        Existing stations are reused (and gain the new line); unknown stations
        are created.

        Raises:
            ValueError: on invalid or conflicting input.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry per segment")
        if len(set(station_names)) != len(station_names):
            raise ValueError("a line cannot visit the same station twice")
        if any(c.get("line") == line_name for c in self.data["connections"]):
            raise ValueError(f"line '{line_name}' already exists")
        for d in distances:
            if not isinstance(d, int) or isinstance(d, bool) or d <= 0:
                raise ValueError("segment distances must be positive integers (meters)")

        for name in station_names:
            st = self.find_station(name)
            if st is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in st["lines"]:
                st["lines"].append(line_name)

        for i, d in enumerate(distances):
            self.data["connections"].append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": d,
                "line": line_name,
            })

    def update_station_lines(self, name, lines):
        """Replace the line list of station ``name``.

        Raises:
            KeyError: if the station does not exist.
        """
        st = self.find_station(name)
        if st is None:
            raise KeyError(f"station '{name}' does not exist")
        st["lines"] = list(dict.fromkeys(lines))

    def rename_station(self, old_name, new_name):
        """Rename a station in the station list and in all connections.

        Raises:
            KeyError: if the station does not exist.
            ValueError: if ``new_name`` is empty or already used.
        """
        new_name = (new_name or "").strip()
        if not new_name:
            raise ValueError("new station name must not be empty")
        st = self.find_station(old_name)
        if st is None:
            raise KeyError(f"station '{old_name}' does not exist")
        if self.find_station(new_name) is not None:
            raise ValueError(f"station '{new_name}' already exists")
        st["name"] = new_name
        for conn in self.data["connections"]:
            if conn["source"] == old_name:
                conn["source"] = new_name
            if conn["dest"] == old_name:
                conn["dest"] = new_name

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connection(s) between two stations.

        Args:
            source, dest: station names (order does not matter).
            distance: new distance in meters (positive integer).
            line: restrict the update to this line, or None for all.

        Returns:
            int: number of connections updated.

        Raises:
            ValueError: if the distance is invalid.
            KeyError: if no matching connection exists.
        """
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        count = 0
        for conn in self.data["connections"]:
            same_pair = {conn["source"], conn["dest"]} == {source, dest}
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        return count

    def to_dict(self):
        """Return a deep copy of the current dataset."""
        return copy.deepcopy(self.data)

    def save(self, path=DATA_FILE_PATH):
        """Write the dataset to ``path`` as JSON."""
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)
