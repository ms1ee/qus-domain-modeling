"""Data management: integrity checks and update operations on the subway dataset.

All update functions operate on the raw dataset dictionary returned by
``data_loader.load_subway_data``. After updates, call ``data_loader.build_network``
to rebuild the in-memory graph.
"""

import json
import os
from collections import deque
from typing import Dict, List, Optional, Sequence, Set, Tuple

try:
    from .data_loader import DATA_FILE_PATH
except ImportError:
    from data_loader import DATA_FILE_PATH

# Representative station for each main line, used for coverage checks.
REPRESENTATIVE_STATIONS: Dict[str, str] = {
    "Line 1": "苹果园",
    "Line 2": "西直门",
    "Line 4": "北京南站",
    "Line 5": "宋家庄",
    "Line 6": "海淀五路居",
    "Line 8": "朱辛庄",
    "Line 10": "国贸",
    "Line 13": "西二旗",
    "Line 14": "张郭庄",
    "Line 15": "后沙峪",
}

# Plausible range of inter-station distances in meters.
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 15000


def check_data_integrity(data: dict) -> List[str]:
    """Run data integrity checks and return a list of human-readable issues.

    Checks performed:
        * Structure and station name uniqueness.
        * Coverage of representative stations of the main lines.
        * Connection validity (known stations, serving line, positive distance).
        * Duplicate connections and distance plausibility.
        * Connectivity of the network.

    Returns:
        An empty list if no issues were found.
    """
    issues: List[str] = []
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        return ["Data must contain 'stations' and 'connections' lists"]

    lines_by_station: Dict[str, Set[str]] = {}
    for index, station in enumerate(stations):
        name = station.get("name")
        if not name:
            issues.append(f"Station at index {index} has no name")
            continue
        if name in lines_by_station:
            issues.append(f"Duplicate station name: '{name}'")
            continue
        lines = station.get("lines") or []
        if not lines:
            issues.append(f"Station '{name}' is not assigned to any line")
        lines_by_station[name] = set(lines)

    # Coverage of representative stations.
    for line, representative in REPRESENTATIVE_STATIONS.items():
        if representative not in lines_by_station:
            issues.append(f"Representative station '{representative}' of {line} is missing")

    # Connection integrity and distance accuracy.
    adjacency: Dict[str, Set[str]] = {name: set() for name in lines_by_station}
    seen: Set[Tuple[frozenset, str]] = set()
    for index, connection in enumerate(connections):
        src = connection.get("source")
        dst = connection.get("dest")
        distance = connection.get("distance")
        line = connection.get("line")
        label = f"Connection #{index} ({src} - {dst})"

        if src not in lines_by_station or dst not in lines_by_station:
            issues.append(f"{label}: refers to an unknown station")
            continue
        if src == dst:
            issues.append(f"{label}: station connected to itself")
            continue
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            issues.append(f"{label}: distance must be a positive number of meters")
            continue
        if distance < MIN_PLAUSIBLE_DISTANCE_M or distance > MAX_PLAUSIBLE_DISTANCE_M:
            issues.append(f"{label}: distance {distance} m is outside the plausible range")
        if line not in lines_by_station[src] or line not in lines_by_station[dst]:
            issues.append(f"{label}: line '{line}' does not serve both stations")

        key = (frozenset((src, dst)), line)
        if key in seen:
            issues.append(f"{label}: duplicate connection on line '{line}'")
            continue
        seen.add(key)
        adjacency[src].add(dst)
        adjacency[dst].add(src)

    # Connectivity check via breadth-first search over station names.
    visited: Set[str] = set()
    components = 0
    for start in adjacency:
        if start in visited:
            continue
        components += 1
        queue = deque([start])
        visited.add(start)
        while queue:
            current = queue.popleft()
            for neighbour in adjacency[current]:
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
    if components > 1:
        issues.append(f"Network is split into {components} disconnected components")

    return issues


def _find_station(data: dict, name: str) -> Optional[dict]:
    """Return the station record with the given name, or None."""
    for station in data["stations"]:
        if station["name"] == name:
            return station
    return None


def add_line(data: dict, line_name: str, station_names: Sequence[str], distances: Sequence[float]) -> None:
    """Add a new line to the dataset.

    Args:
        data: Dataset dictionary to modify in place.
        line_name: Name of the new line (must not already exist).
        station_names: Ordered station sequence of the line (at least two).
        distances: Distances in meters between consecutive stations
            (length must be ``len(station_names) - 1``).

    Raises:
        ValueError: On invalid input or if the line already exists.
    """
    if not line_name:
        raise ValueError("Line name must not be empty")
    if len(station_names) < 2:
        raise ValueError("A line needs at least two stations")
    if len(distances) != len(station_names) - 1:
        raise ValueError("Number of distances must equal number of stations minus one")
    if any(d <= 0 for d in distances):
        raise ValueError("All distances must be positive")
    for station in data["stations"]:
        if line_name in station.get("lines", []):
            raise ValueError(f"Line '{line_name}' already exists")

    for name in station_names:
        station = _find_station(data, name)
        if station is None:
            data["stations"].append({"name": name, "lines": [line_name]})
        else:
            station.setdefault("lines", []).append(line_name)

    for index, distance in enumerate(distances):
        data["connections"].append({
            "source": station_names[index],
            "dest": station_names[index + 1],
            "distance": int(distance),
            "line": line_name,
        })


def modify_station(data: dict, old_name: str, new_name: Optional[str] = None,
                   lines: Optional[Sequence[str]] = None) -> None:
    """Rename a station and/or replace its line affiliations.

    Raises:
        KeyError: If the station does not exist.
        ValueError: If the new name is already used by another station.
    """
    station = _find_station(data, old_name)
    if station is None:
        raise KeyError(f"Station '{old_name}' does not exist")
    if new_name and new_name != old_name:
        if _find_station(data, new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")
        station["name"] = new_name
        for connection in data["connections"]:
            if connection["source"] == old_name:
                connection["source"] = new_name
            if connection["dest"] == old_name:
                connection["dest"] = new_name
    if lines is not None:
        station["lines"] = list(lines)


def update_distance(data: dict, source: str, dest: str, line: str, distance: float) -> None:
    """Update the distance of an existing connection on the given line.

    Raises:
        ValueError: If the distance is not positive.
        KeyError: If no such connection exists.
    """
    if distance <= 0:
        raise ValueError("Distance must be positive")
    for connection in data["connections"]:
        if connection["line"] != line:
            continue
        if {connection["source"], connection["dest"]} == {source, dest}:
            connection["distance"] = int(distance)
            return
    raise KeyError(f"No connection between '{source}' and '{dest}' on '{line}'")


def save_subway_data(data: dict, path: str = DATA_FILE_PATH) -> None:
    """Write the dataset dictionary to a JSON file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
