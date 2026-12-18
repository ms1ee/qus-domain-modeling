"""Data management: integrity checks and data update operations."""

import copy

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data

# Main lines that must be represented in the network (PRD section 4.1).
EXPECTED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Distances above this value (meters) between adjacent stations are suspicious.
MAX_REASONABLE_DISTANCE = 10000


class IntegrityReport:
    """Collected results of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        return not self.errors

    def format(self):
        lines = ["Data integrity check"]
        lines.append(f"  Errors: {len(self.errors)}")
        for msg in self.errors:
            lines.append(f"    [ERROR] {msg}")
        lines.append(f"  Warnings: {len(self.warnings)}")
        for msg in self.warnings:
            lines.append(f"    [WARN] {msg}")
        for msg in self.info:
            lines.append(f"    [INFO] {msg}")
        lines.append("  Result: " + ("PASSED" if self.ok else "FAILED"))
        return "\n".join(lines)


def check_integrity(data, expected_lines=None):
    """Run station coverage, connection integrity and distance accuracy checks."""
    if expected_lines is None:
        expected_lines = EXPECTED_MAIN_LINES
    report = IntegrityReport()

    stations = data.get("stations") if isinstance(data, dict) else None
    connections = data.get("connections") if isinstance(data, dict) else None
    if not isinstance(stations, list) or not isinstance(connections, list):
        report.errors.append("data must contain 'stations' and 'connections' lists")
        return report

    # Station data
    names = set()
    station_lines = {}
    for st in stations:
        name = st.get("name") if isinstance(st, dict) else None
        if not isinstance(name, str) or not name.strip():
            report.errors.append(f"station entry without a valid name: {st!r}")
            continue
        if name in names:
            report.errors.append(f"duplicate station name: {name}")
        names.add(name)
        lines = st.get("lines") if isinstance(st, dict) else None
        if not isinstance(lines, list) or not lines:
            report.errors.append(f"station '{name}' has no lines")
            lines = []
        station_lines[name] = set(lines)

    # Connection data
    seen = set()
    adjacency = set()
    lines_to_stations = {}
    for conn in connections:
        if not isinstance(conn, dict):
            report.errors.append(f"connection entry is not an object: {conn!r}")
            continue
        src, dst = conn.get("source"), conn.get("dest")
        dist, line = conn.get("distance"), conn.get("line")
        if src not in names:
            report.errors.append(f"connection source not a known station: {src}")
        if dst not in names:
            report.errors.append(f"connection dest not a known station: {dst}")
        if src == dst:
            report.errors.append(f"self-loop connection at station: {src}")
        # Distance accuracy
        if not isinstance(dist, int) or isinstance(dist, bool) or dist <= 0:
            report.errors.append(f"invalid distance {dist!r} between {src} and {dst}")
        elif dist > MAX_REASONABLE_DISTANCE:
            report.warnings.append(
                f"distance {dist} m between {src} and {dst} seems too large")
        key = (src, dst, line)
        if key in seen:
            report.errors.append(f"duplicate connection {src} -> {dst} on {line}")
        seen.add(key)
        adjacency.add((src, dst))
        lines_to_stations.setdefault(line, set()).update([src, dst])

    # Connection symmetry
    for src, dst in sorted(adjacency, key=str):
        if (dst, src) not in adjacency:
            report.warnings.append(f"one-way connection {src} -> {dst}")

    # Station coverage of main lines
    for line in expected_lines:
        if line not in lines_to_stations:
            report.errors.append(f"main line missing from network: {line}")
        else:
            report.info.append(f"{line}: {len(lines_to_stations[line])} stations")

    # Consistency between station line lists and connections
    for name, lines in station_lines.items():
        for line in lines:
            if name not in lines_to_stations.get(line, set()):
                report.warnings.append(
                    f"station '{name}' lists line '{line}' but has no connection on it")

    return report


class SubwayDataManager:
    """Modifies subway data in memory and can save it back to disk."""

    def __init__(self, data):
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        return cls(load_subway_data(path))

    def _station(self, name):
        for st in self.data["stations"]:
            if st["name"] == name:
                return st
        return None

    def _find_connections(self, source, dest, line=None, bidirectional=True):
        found = []
        for conn in self.data["connections"]:
            forward = conn["source"] == source and conn["dest"] == dest
            backward = bidirectional and conn["source"] == dest and conn["dest"] == source
            if (forward or backward) and (line is None or conn["line"] == line):
                found.append(conn)
        return found

    def add_line(self, line_name, station_names, distances):
        """Add a new line through station_names with distances (meters) between neighbours.

        Existing stations are kept and gain the new line (making them transfer
        stations). Connections are added in both directions.
        Returns the number of connections added.
        """
        if not line_name or not isinstance(line_name, str):
            raise ValueError("line name must be a non-empty string")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one value per adjacent station pair")
        if any((not isinstance(d, int)) or d <= 0 for d in distances):
            raise ValueError("distances must be positive integers (meters)")
        if any(c["line"] == line_name for c in self.data["connections"]):
            raise ValueError(f"line already exists: {line_name}")

        for name in station_names:
            st = self._station(name)
            if st is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in st["lines"]:
                st["lines"].append(line_name)

        added = 0
        for (a, b), dist in zip(zip(station_names, station_names[1:]), distances):
            self.data["connections"].append({"source": a, "dest": b, "distance": dist, "line": line_name})
            self.data["connections"].append({"source": b, "dest": a, "distance": dist, "line": line_name})
            added += 2
        return added

    def modify_station(self, old_name, new_name=None, add_lines=None):
        """Rename a station and/or add lines to it."""
        st = self._station(old_name)
        if st is None:
            raise KeyError(f"unknown station: {old_name}")
        if new_name and new_name != old_name:
            if self._station(new_name) is not None:
                raise ValueError(f"station already exists: {new_name}")
            st["name"] = new_name
            for conn in self.data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
        for line in add_lines or []:
            if line not in st["lines"]:
                st["lines"].append(line)

    def update_distance(self, source, dest, distance, line=None, bidirectional=True):
        """Update the distance (meters) of connections between two stations.

        Returns the number of connections updated.
        """
        if not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        matches = self._find_connections(source, dest, line, bidirectional)
        if not matches:
            raise KeyError(f"no connection between {source} and {dest}")
        for conn in matches:
            conn["distance"] = distance
        return len(matches)

    def save(self, path=DATA_FILE_PATH):
        save_subway_data(self.data, path)
