"""Data loading, graph construction, integrity checks and data updates for the
Beijing Subway network stored in ``subway_data.json``."""
import json
import os
from collections import deque
from typing import Optional

from models import Edge, Graph

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")

# Main lines that must be covered by the network data.
MAIN_LINES = [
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
]

# Distances above this value (meters) are considered implausible between adjacent stations.
MAX_PLAUSIBLE_DISTANCE_METERS = 20000


class DataError(Exception):
    """Raised when the subway data is malformed or an update is invalid."""


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway data file."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise DataError("Subway data root must be a JSON object")
    data.setdefault("stations", [])
    data.setdefault("connections", [])
    return data


def save_subway_data(data: dict, path: str = DATA_FILE_PATH) -> None:
    """Write the subway data back to a JSON file."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _ensure_station(graph: Graph, name: str) -> None:
    """Register a station in the graph, assigning the next free number if needed."""
    if not graph.has_station(name):
        graph.set_station_number(name, len(graph.station_to_number))
    graph.station_lines.setdefault(name, [])


def _add_station_line(graph: Graph, name: str, line: str) -> None:
    """Record that a station is served by ``line`` (no duplicates)."""
    lines = graph.station_lines.setdefault(name, [])
    if line not in lines:
        lines.append(line)


def build_graph(data: dict) -> Graph:
    """Build the weighted undirected subway graph from the raw data dictionary.

    Station numbers are assigned here (the Graph itself does not assign them).
    Each connection becomes an undirected Edge weighted by its distance in meters.
    """
    graph = Graph()
    try:
        for entry in data.get("stations", []):
            name = entry["name"]
            _ensure_station(graph, name)
            for line in entry.get("lines", []):
                _add_station_line(graph, name, line)

        for conn in data.get("connections", []):
            src = conn["source"]
            dst = conn["dest"]
            line = conn["line"]
            distance = conn["distance"]
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                raise DataError(f"Connection {src} - {dst} has non-numeric distance")
            if distance < 0:
                raise DataError(f"Connection {src} - {dst} has negative distance")
            _ensure_station(graph, src)
            _ensure_station(graph, dst)
            _add_station_line(graph, src, line)
            _add_station_line(graph, dst, line)
            graph.add_edge(
                Edge(graph.number_of(src), graph.number_of(dst), float(distance), line)
            )
    except KeyError as exc:
        raise DataError(f"Missing field in subway data: {exc}") from None
    return graph


def _count_components(adjacency: dict[str, set[str]]) -> int:
    """Count connected components of an adjacency mapping using BFS."""
    seen: set[str] = set()
    components = 0
    for start in adjacency:
        if start in seen:
            continue
        components += 1
        queue = deque([start])
        seen.add(start)
        while queue:
            node = queue.popleft()
            for neighbour in adjacency.get(node, ()):
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
    return components


def check_data_integrity(data: dict) -> list[str]:
    """Run data integrity checks and return a list of human-readable problems.

    An empty list means every check passed. Checks cover:
      * station data coverage (main lines present),
      * connection integrity (known endpoints, lines served by both endpoints,
        no duplicate contradictory distances, connectivity),
      * distance accuracy (positive, plausible distances).
    """
    problems: list[str] = []
    stations = data.get("stations", [])
    connections = data.get("connections", [])
    if not isinstance(stations, list):
        problems.append("'stations' must be a list")
        stations = []
    if not isinstance(connections, list):
        problems.append("'connections' must be a list")
        connections = []

    # ---- station data -------------------------------------------------------
    station_lines: dict[str, set[str]] = {}
    for idx, entry in enumerate(stations):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) \
                or not entry["name"].strip():
            problems.append(f"station entry #{idx} has no valid name")
            continue
        name = entry["name"]
        if name in station_lines:
            problems.append(f"duplicate station name: '{name}'")
            continue
        lines = entry.get("lines", [])
        if not isinstance(lines, list) or not lines:
            problems.append(f"station '{name}' has no lines")
            station_lines[name] = set()
        else:
            station_lines[name] = set(lines)

    # ---- coverage of main lines --------------------------------------------
    present_lines: set[str] = set()
    for lines in station_lines.values():
        present_lines |= lines
    for conn in connections:
        if isinstance(conn, dict) and "line" in conn:
            present_lines.add(conn["line"])
    for line in MAIN_LINES:
        if line not in present_lines:
            problems.append(f"main line '{line}' is not covered by the network data")

    # ---- connection integrity and distance accuracy ------------------------
    adjacency: dict[str, set[str]] = {name: set() for name in station_lines}
    pair_distance: dict[tuple, float] = {}
    for idx, conn in enumerate(connections):
        if not isinstance(conn, dict):
            problems.append(f"connection #{idx} is not an object")
            continue
        missing = [key for key in ("source", "dest", "distance", "line") if key not in conn]
        if missing:
            problems.append(f"connection #{idx} missing fields: {', '.join(missing)}")
            continue
        src, dst, dist, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
        valid = True
        for endpoint in (src, dst):
            if endpoint not in station_lines:
                problems.append(f"connection #{idx} references unknown station '{endpoint}'")
                valid = False
        if src == dst:
            problems.append(f"connection #{idx} connects station '{src}' to itself")
            valid = False
        if isinstance(dist, bool) or not isinstance(dist, (int, float)) \
                or dist <= 0 or dist > MAX_PLAUSIBLE_DISTANCE_METERS:
            problems.append(
                f"connection #{idx} ({src} - {dst}, {line}) has implausible distance {dist}"
            )
            valid = False
        if not valid:
            continue
        for endpoint in (src, dst):
            if line not in station_lines[endpoint]:
                problems.append(f"station '{endpoint}' is not listed on line '{line}'")
        key = (frozenset((src, dst)), line)
        if key in pair_distance and pair_distance[key] != dist:
            problems.append(
                f"inconsistent distances between '{src}' and '{dst}' on '{line}': "
                f"{pair_distance[key]} vs {dist}"
            )
        pair_distance.setdefault(key, dist)
        adjacency[src].add(dst)
        adjacency[dst].add(src)

    # ---- connectivity -------------------------------------------------------
    if station_lines:
        for name, neighbours in adjacency.items():
            if not neighbours:
                problems.append(f"station '{name}' has no connections")
        components = _count_components(adjacency)
        if components > 1:
            problems.append(f"network is disconnected: {components} components found")
    return problems


def _find_station(data: dict, name: str) -> Optional[dict]:
    """Return the station entry with the given name, or None."""
    for entry in data.get("stations", []):
        if entry.get("name") == name:
            return entry
    return None


def add_line(data: dict, line_name: str, station_names: list[str], distances: list[int]) -> None:
    """Add a new line with an ordered station sequence and inter-station distances (meters)."""
    line_name = line_name.strip()
    if not line_name:
        raise DataError("Line name must not be empty")
    stations = data.setdefault("stations", [])
    connections = data.setdefault("connections", [])
    if any(line_name in entry.get("lines", []) for entry in stations) \
            or any(conn.get("line") == line_name for conn in connections):
        raise DataError(f"Line '{line_name}' already exists")
    if len(station_names) < 2:
        raise DataError("A line needs at least two stations")
    if len(set(station_names)) != len(station_names):
        raise DataError("Station sequence contains duplicates")
    if len(distances) != len(station_names) - 1:
        raise DataError("Number of distances must be one less than number of stations")
    for dist in distances:
        if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist <= 0:
            raise DataError(f"Invalid distance: {dist}")

    index = {entry["name"]: entry for entry in stations}
    for name in station_names:
        if name in index:
            lines = index[name].setdefault("lines", [])
            if line_name not in lines:
                lines.append(line_name)
        else:
            entry = {"name": name, "lines": [line_name]}
            stations.append(entry)
            index[name] = entry
    for src, dst, dist in zip(station_names, station_names[1:], distances):
        connections.append({"source": src, "dest": dst, "distance": int(dist), "line": line_name})


def modify_station(data: dict, old_name: str, new_name: Optional[str] = None,
                   lines: Optional[list[str]] = None) -> dict:
    """Rename a station and/or replace its lines. Returns the updated station entry."""
    entry = _find_station(data, old_name)
    if entry is None:
        raise DataError(f"Station '{old_name}' does not exist")
    if new_name and new_name != old_name:
        if _find_station(data, new_name) is not None:
            raise DataError(f"Station '{new_name}' already exists")
        entry["name"] = new_name
        for conn in data.get("connections", []):
            if conn.get("source") == old_name:
                conn["source"] = new_name
            if conn.get("dest") == old_name:
                conn["dest"] = new_name
    if lines is not None:
        entry["lines"] = list(dict.fromkeys(lines))
    return entry


def update_distance(data: dict, source: str, dest: str, distance: int,
                    line: Optional[str] = None) -> int:
    """Update the distance between two adjacent stations. Returns the number of connections updated."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise DataError(f"Invalid distance: {distance}")
    count = 0
    for conn in data.get("connections", []):
        same_pair = {conn.get("source"), conn.get("dest")} == {source, dest}
        if same_pair and (line is None or conn.get("line") == line):
            conn["distance"] = int(distance)
            count += 1
    if count == 0:
        raise DataError(f"No connection between '{source}' and '{dest}'")
    return count


class DataManager:
    """High-level manager for the subway dataset (loading, checks, updates)."""

    def __init__(self, source_file: str = DATA_FILE_PATH):
        self.source_file = source_file
        self.data: Optional[dict] = None
        self.last_check_passed = False

    def load(self) -> dict:
        """Load the dataset from the source file."""
        self.data = load_subway_data(self.source_file)
        return self.data

    def _require_data(self) -> dict:
        """Return loaded data, loading it on demand."""
        if self.data is None:
            self.load()
        return self.data

    def build_graph(self) -> Graph:
        """Build a graph from the current dataset."""
        return build_graph(self._require_data())

    def check_integrity(self) -> list[str]:
        """Run integrity checks and record whether they passed."""
        problems = check_data_integrity(self._require_data())
        self.last_check_passed = not problems
        return problems

    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line to the dataset."""
        add_line(self._require_data(), line_name, station_names, distances)

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       lines: Optional[list[str]] = None) -> dict:
        """Modify a station's name and/or lines."""
        return modify_station(self._require_data(), old_name, new_name, lines)

    def update_distance(self, source: str, dest: str, distance: int,
                        line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations."""
        return update_distance(self._require_data(), source, dest, distance, line)

    def save(self, path: Optional[str] = None) -> None:
        """Persist the current dataset to disk."""
        save_subway_data(self._require_data(), path or self.source_file)
