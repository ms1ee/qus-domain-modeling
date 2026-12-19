"""
Data management for the subway network.

Provides:
    * integrity checks (station coverage, connection consistency, distance accuracy),
    * update operations (add a line, modify a station, update a distance),
    * persistence of the dataset back to JSON.
"""

import copy
import json

from data_loader import DATA_FILE_PATH, load_subway_data
from network import build_network

# Representative main lines that must be covered by the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

SEVERITY_ERROR = "ERROR"
SEVERITY_WARNING = "WARNING"

# Distances outside this range (meters) between adjacent stations look suspicious.
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


def check_integrity(data: dict) -> list:
    """
    Run data integrity checks on a raw dataset.

    Returns:
        A list of ``(severity, message)`` tuples. An empty list means no issues.
    """
    issues = []

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        return [(SEVERITY_ERROR, "Dataset must contain 'stations' and 'connections' lists")]

    # --- Station data ---
    station_lines = {}
    for index, station in enumerate(stations):
        if not isinstance(station, dict) or "name" not in station:
            issues.append((SEVERITY_ERROR, f"Station entry #{index} has no 'name'"))
            continue
        name = str(station["name"]).strip()
        if name in station_lines:
            issues.append((SEVERITY_ERROR, f"Duplicate station name '{name}'"))
        lines = station.get("lines", [])
        if not lines:
            issues.append((SEVERITY_WARNING, f"Station '{name}' has no lines"))
        station_lines[name] = set(str(line) for line in lines)

    # --- Coverage of main lines ---
    covered_lines = set()
    for lines in station_lines.values():
        covered_lines.update(lines)
    for line in REQUIRED_MAIN_LINES:
        if line not in covered_lines:
            issues.append((SEVERITY_WARNING, f"Main line '{line}' is not covered by the dataset"))

    # --- Connection integrity and distance accuracy ---
    seen = set()
    forward = set()
    connected_stations = set()
    for index, connection in enumerate(connections):
        try:
            source = str(connection["source"]).strip()
            dest = str(connection["dest"]).strip()
            distance = connection["distance"]
            line = str(connection["line"])
        except (KeyError, TypeError):
            issues.append((SEVERITY_ERROR, f"Connection #{index} is missing required fields"))
            continue

        if source not in station_lines or dest not in station_lines:
            issues.append((SEVERITY_ERROR, f"Connection '{source}' -> '{dest}' references an unknown station"))
            continue
        if source == dest:
            issues.append((SEVERITY_ERROR, f"Connection on '{line}' starts and ends at '{source}'"))

        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            issues.append((SEVERITY_ERROR, f"Connection '{source}' -> '{dest}' has invalid distance {distance!r}"))
        else:
            if not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
                issues.append((SEVERITY_WARNING,
                               f"Distance {distance} m between '{source}' and '{dest}' looks implausible"))
            if isinstance(distance, float) and not distance.is_integer():
                issues.append((SEVERITY_WARNING,
                               f"Distance {distance} m between '{source}' and '{dest}' is not an integer"))

        key = (source, dest, line)
        if key in seen:
            issues.append((SEVERITY_WARNING, f"Duplicate connection '{source}' -> '{dest}' on '{line}'"))
        seen.add(key)

        for name in (source, dest):
            if line not in station_lines[name]:
                issues.append((SEVERITY_WARNING,
                               f"Station '{name}' does not list line '{line}' used by a connection"))

        forward.add((source, dest))
        connected_stations.update((source, dest))

    # --- Bidirectional relationships (directed graph: both directions should be listed) ---
    for source, dest in sorted(forward):
        if (dest, source) not in forward:
            issues.append((SEVERITY_WARNING, f"No reverse connection listed for '{source}' -> '{dest}'"))

    for name in sorted(station_lines):
        if name not in connected_stations:
            issues.append((SEVERITY_WARNING, f"Station '{name}' has no connections"))

    return issues


class DataManager:
    """
    Holds the raw dataset, the derived network, and supports updates.

    Attributes:
        data: The raw dataset dictionary.
        network: The ``Network`` built from ``data``.
        path: File path used by ``save`` when none is given.
    """

    def __init__(self, data=None, path=DATA_FILE_PATH):
        self.path = path
        self.data = copy.deepcopy(data) if data is not None else load_subway_data(path)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])
        self.network = build_network(self.data)

    def _rebuild(self) -> None:
        self.network = build_network(self.data)

    def check(self) -> list:
        """Run the integrity checks on the current dataset."""
        return check_integrity(self.data)

    def add_line(self, line_name, station_names, distances_m) -> None:
        """
        Add a new line.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered station names along the line (at least two).
            distances_m: Distances in meters between consecutive stations.
        """
        line_name = str(line_name).strip()
        stations = [str(name).strip() for name in station_names]
        if not line_name:
            raise ValueError("Line name must not be empty")
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances_m) != len(stations) - 1:
            raise ValueError("Exactly one distance per pair of consecutive stations is required")
        if any(not isinstance(d, (int, float)) or d <= 0 for d in distances_m):
            raise ValueError("Distances must be positive numbers")
        if any(line_name in station.get("lines", []) for station in self.data["stations"]):
            raise ValueError(f"Line '{line_name}' already exists")

        existing = {str(st["name"]).strip(): st for st in self.data["stations"]}
        for name in stations:
            if name in existing:
                if line_name not in existing[name]["lines"]:
                    existing[name]["lines"].append(line_name)
            else:
                record = {"name": name, "lines": [line_name]}
                self.data["stations"].append(record)
                existing[name] = record

        for source, dest, distance in zip(stations, stations[1:], distances_m):
            self.data["connections"].append({"source": source, "dest": dest,
                                             "distance": int(distance), "line": line_name})
            self.data["connections"].append({"source": dest, "dest": source,
                                             "distance": int(distance), "line": line_name})
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None) -> None:
        """
        Rename a station and/or replace its list of lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        station = next((st for st in self.data["stations"] if str(st["name"]).strip() == old_name), None)
        if station is None:
            raise KeyError(f"Station '{old_name}' does not exist")

        if new_name is not None and new_name != old_name:
            new_name = str(new_name).strip()
            if any(str(st["name"]).strip() == new_name for st in self.data["stations"]):
                raise ValueError(f"Station '{new_name}' already exists")
            station["name"] = new_name
            for connection in self.data["connections"]:
                if str(connection["source"]).strip() == old_name:
                    connection["source"] = new_name
                if str(connection["dest"]).strip() == old_name:
                    connection["dest"] = new_name

        if lines is not None:
            station["lines"] = [str(line) for line in lines]
        self._rebuild()

    def update_distance(self, source, dest, distance_m) -> int:
        """
        Update the distance of the connection between two stations (both directions).

        Returns:
            Number of connections updated.

        Raises:
            KeyError: If no connection exists between the two stations.
            ValueError: If the distance is not positive.
        """
        if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)) or distance_m <= 0:
            raise ValueError("Distance must be a positive number of meters")
        updated = 0
        for connection in self.data["connections"]:
            pair = (str(connection["source"]).strip(), str(connection["dest"]).strip())
            if pair in ((source, dest), (dest, source)):
                connection["distance"] = int(distance_m)
                updated += 1
        if updated == 0:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        self._rebuild()
        return updated

    def save(self, path=None) -> str:
        """Write the dataset to a JSON file and return the path written."""
        target = path or self.path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
        return target
