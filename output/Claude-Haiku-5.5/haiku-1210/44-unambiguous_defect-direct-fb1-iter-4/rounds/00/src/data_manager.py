"""Data integrity checking and data update operations for the subway dataset."""

import copy
import json
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from subway_network import SubwayNetwork

# Main lines that the dataset is expected to cover.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations whose presence indicates good coverage.
REPRESENTATIVE_STATIONS = ("Pingguoyuan", "Xizhimen", "Dongzhimen", "Beijing Zoo", "Sihui East")

# Plausible range for a single inter-station distance, in meters.
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


class DataUpdateError(Exception):
    """Raised when a data update request is invalid."""


class IntegrityReport:
    """Result of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self):
        """Return the report as multi-line text."""
        lines = ["Data integrity check", "-" * 40]
        lines.extend(f"[INFO] {message}" for message in self.info)
        lines.extend(f"[WARN] {message}" for message in self.warnings)
        lines.extend(f"[ERROR] {message}" for message in self.errors)
        status = "PASSED" if self.ok else "FAILED"
        lines.append("-" * 40)
        lines.append(
            f"Result: {status} ({len(self.errors)} error(s), {len(self.warnings)} warning(s))"
        )
        return "\n".join(lines)


def _is_positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class DataManager:
    """Manages an in-memory copy of the subway dataset.

    Supports integrity checks, adding lines, modifying stations, updating
    distances, and saving the dataset back to a JSON file.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise TypeError("data must be a dict")
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a DataManager from a JSON file."""
        return cls(load_subway_data(path))

    def build_network(self):
        """Build a SubwayNetwork from the current dataset."""
        return SubwayNetwork(self.data)

    # ----- integrity checks -----------------------------------------------
    def check_integrity(self):
        """Run coverage, connection, and distance checks.

        Returns:
            IntegrityReport with errors, warnings and informational messages.
        """
        report = IntegrityReport()
        stations = self.data["stations"]
        connections = self.data["connections"]

        names = []
        station_lines = {}
        all_lines = set()
        for entry in stations:
            name = str(entry.get("name", "")).strip()
            if not name:
                report.errors.append("a station entry has no name")
                continue
            if name in station_lines:
                report.errors.append(f"duplicate station name '{name}'")
                continue
            lines = [str(line).strip() for line in entry.get("lines", [])]
            names.append(name)
            station_lines[name] = set(lines)
            all_lines.update(lines)
            if not lines:
                report.warnings.append(f"station '{name}' is not assigned to any line")

        # Coverage checks.
        for line in MAIN_LINES:
            if line not in all_lines:
                report.warnings.append(f"main line '{line}' is not covered by any station")
        for station in REPRESENTATIVE_STATIONS:
            if station not in station_lines:
                report.warnings.append(f"representative station '{station}' is missing")

        # Connection checks.
        degree = {name: 0 for name in names}
        adjacency = {name: set() for name in names}
        seen_pairs = set()
        for index, conn in enumerate(connections):
            label = f"connection #{index}"
            src = str(conn.get("source", "")).strip()
            dst = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            distance = conn.get("distance")
            if src not in station_lines or dst not in station_lines:
                report.errors.append(f"{label} references an unknown station ('{src}' -> '{dst}')")
                continue
            if src == dst:
                report.errors.append(f"{label} is a self-loop at '{src}'")
                continue
            if not _is_positive_int(distance):
                report.errors.append(f"{label} ('{src}' -> '{dst}') has an invalid distance {distance!r}")
                continue
            if distance < MIN_PLAUSIBLE_DISTANCE or distance > MAX_PLAUSIBLE_DISTANCE:
                report.warnings.append(
                    f"{label} ('{src}' -> '{dst}') distance {distance} m is outside the plausible range"
                )
            if line not in station_lines[src] or line not in station_lines[dst]:
                report.warnings.append(
                    f"{label} line '{line}' is not served by both '{src}' and '{dst}'"
                )
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                report.warnings.append(f"{label} duplicates an existing connection on '{line}'")
            seen_pairs.add(key)
            degree[src] += 1
            degree[dst] += 1
            adjacency[src].add(dst)
            adjacency[dst].add(src)

        isolated = [name for name in names if degree[name] == 0]
        for name in isolated:
            report.warnings.append(f"station '{name}' has no connections")

        # Connectivity check.
        components = []
        visited = set()
        for name in names:
            if name in visited:
                continue
            component = []
            queue = deque([name])
            visited.add(name)
            while queue:
                current = queue.popleft()
                component.append(current)
                for nxt in adjacency[current]:
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            components.append(component)
        if len(components) > 1:
            sizes = sorted((len(c) for c in components), reverse=True)
            report.warnings.append(
                f"network is split into {len(components)} disconnected components (sizes {sizes})"
            )

        report.info.append(
            f"stations: {len(names)}, connections: {len(connections)}, lines: {len(all_lines)}"
        )
        return report

    # ----- data update operations ------------------------------------------
    def _find_station(self, name):
        for entry in self.data["stations"]:
            if entry.get("name") == name:
                return entry
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: name of the new line (must not already exist).
            station_names: ordered list of station names on the line. Unknown
                stations are created; existing ones gain the new line.
            distances: list of positive integer distances (meters), one per
                consecutive pair of stations.

        Raises:
            DataUpdateError: if the request is invalid.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise DataUpdateError("line name cannot be empty")
        for entry in self.data["stations"]:
            if line_name in entry.get("lines", []):
                raise DataUpdateError(f"line '{line_name}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise DataUpdateError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise DataUpdateError("a line cannot contain the same station twice")
        if len(distances) != len(names) - 1:
            raise DataUpdateError("exactly one distance is required per consecutive station pair")
        for value in distances:
            if not _is_positive_int(value):
                raise DataUpdateError(f"invalid distance {value!r}; expected a positive integer")

        for name in names:
            entry = self._find_station(name)
            if entry is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            else:
                entry.setdefault("lines", [])
                if line_name not in entry["lines"]:
                    entry["lines"].append(line_name)
        for index, distance in enumerate(distances):
            self.data["connections"].append({
                "source": names[index],
                "dest": names[index + 1],
                "distance": distance,
                "line": line_name,
            })

    def modify_station(self, name, new_name=None, lines=None):
        """Change a station's name and/or its line list.

        Raises:
            DataUpdateError: if the station does not exist or the new name is taken.
        """
        entry = self._find_station(name)
        if entry is None:
            raise DataUpdateError(f"station '{name}' does not exist")
        if lines is not None:
            entry["lines"] = [str(line).strip() for line in lines if str(line).strip()]
        if new_name and new_name != name:
            new_name = str(new_name).strip()
            if self._find_station(new_name) is not None:
                raise DataUpdateError(f"station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name
        return entry

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connections between two stations.

        Returns:
            Number of connections updated.

        Raises:
            DataUpdateError: if the distance is invalid or no connection matches.
        """
        if not _is_positive_int(distance):
            raise DataUpdateError(f"invalid distance {distance!r}; expected a positive integer")
        count = 0
        for conn in self.data["connections"]:
            if {conn.get("source"), conn.get("dest")} != {source, dest}:
                continue
            if line is not None and conn.get("line") != line:
                continue
            conn["distance"] = distance
            count += 1
        if count == 0:
            raise DataUpdateError(f"no connection found between '{source}' and '{dest}'")
        return count

    def save(self, path):
        """Write the current dataset to ``path`` as JSON and return the path."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
        return path
