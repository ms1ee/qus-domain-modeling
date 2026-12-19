"""Data management: integrity checks and data update operations."""

import json
from typing import Iterable, List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork

# Representative main lines that must be covered by the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances above this value (meters) between adjacent stations are flagged.
MAX_REASONABLE_DISTANCE_M = 8000


class DataManager:
    """Manages the raw subway dataset: loading, updating, checking and saving.

    Any modification invalidates the cached network, which is rebuilt on the
    next call to ``load_network``.
    """

    def __init__(self, data_file_path: str = DATA_FILE_PATH, data: Optional[dict] = None) -> None:
        self.data_file_path = data_file_path
        self.data = data if data is not None else load_subway_data(data_file_path)
        self._network: Optional[SubwayNetwork] = None

    def load_network(self) -> SubwayNetwork:
        """Return the (cached) subway network built from the current data."""
        if self._network is None:
            self._network = SubwayNetwork(self.data)
        return self._network

    def _invalidate(self) -> None:
        self._network = None

    def _find_station(self, name: str) -> Optional[dict]:
        for station in self.data.get("stations", []):
            if station.get("name") == name:
                return station
        return None

    def _find_connections(self, a: str, b: str, line: Optional[str] = None) -> List[dict]:
        matches = []
        for conn in self.data.get("connections", []):
            pair_match = ((conn.get("source") == a and conn.get("dest") == b)
                          or (conn.get("source") == b and conn.get("dest") == a))
            if pair_match and (line is None or conn.get("line") == line):
                matches.append(conn)
        return matches

    # ----- update operations -------------------------------------------
    def add_line(self, line_name: str, station_names: Iterable[str], distances: Iterable[int]) -> None:
        """Add a new line described by an ordered station sequence and segment distances.

        Stations not yet in the dataset are created; existing stations gain the
        new line in their line list.

        Raises:
            ValueError: on invalid or duplicate input.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        for conn in self.data.get("connections", []):
            if conn.get("line") == line_name:
                raise ValueError(f"line '{line_name}' already exists")

        names = [str(n).strip() for n in station_names]
        distance_list = list(distances)
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line must not repeat a station")
        if len(distance_list) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for d in distance_list:
            if isinstance(d, bool) or not isinstance(d, int) or d <= 0:
                raise ValueError("distances must be positive integers (meters)")

        stations = self.data.setdefault("stations", [])
        for name in names:
            station = self._find_station(name)
            if station is None:
                stations.append({"name": name, "lines": [line_name]})
            else:
                lines = station.setdefault("lines", [])
                if line_name not in lines:
                    lines.append(line_name)

        connections = self.data.setdefault("connections", [])
        for i, d in enumerate(distance_list):
            connections.append({"source": names[i], "dest": names[i + 1],
                                "distance": d, "line": line_name})
        self._invalidate()

    def update_station(self, name: str, lines: Optional[Iterable[str]] = None,
                       new_name: Optional[str] = None) -> None:
        """Modify a station's line list and/or rename it.

        Raises:
            KeyError: if the station does not exist.
            ValueError: if the new name is already used.
        """
        station = self._find_station(name)
        if station is None:
            raise KeyError(f"station '{name}' does not exist")
        if lines is not None:
            station["lines"] = list(lines)
        if new_name and new_name != name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            station["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name
        self._invalidate()

    def update_distance(self, source: str, dest: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations.

        Returns the number of connection records updated.

        Raises:
            ValueError: if the distance is not a positive integer.
            KeyError: if no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        matches = self._find_connections(source, dest, line)
        if not matches:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = distance
        self._invalidate()
        return len(matches)

    def save(self, path: Optional[str] = None) -> None:
        """Write the current dataset to a JSON file."""
        target = path or self.data_file_path
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)

    # ----- integrity checks --------------------------------------------
    def check_integrity(self) -> List[str]:
        """Run data integrity checks and return a list of problem descriptions.

        An empty list means the dataset passed all checks. Checks cover:
            * station coverage of the main lines,
            * connection integrity (known stations, no self loops, no duplicates,
              line consistency, no isolated stations, network connectivity),
            * distance accuracy (positive integers, plausible magnitude).
        """
        problems: List[str] = []
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])

        station_map = {}
        for st in stations:
            name = st.get("name")
            if not name:
                problems.append("a station entry has no name")
                continue
            if name in station_map:
                problems.append(f"duplicate station '{name}'")
            station_map[name] = list(st.get("lines", []))

        # Station data coverage.
        covered = set()
        for lines in station_map.values():
            covered.update(lines)
        for conn in connections:
            covered.add(conn.get("line"))
        for line in MAIN_LINES:
            if line not in covered:
                problems.append(f"main line '{line}' is not covered by the data")
                continue
            count = sum(1 for lines in station_map.values() if line in lines)
            if count < 2:
                problems.append(f"main line '{line}' has fewer than 2 stations")

        # Connection integrity and distance accuracy.
        seen = set()
        connected = set()
        for idx, conn in enumerate(connections):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            dist = conn.get("distance")
            label = f"connection #{idx} ({src} -> {dst}, {line})"

            if src not in station_map:
                problems.append(f"{label}: unknown source station")
            if dst not in station_map:
                problems.append(f"{label}: unknown destination station")
            if src == dst:
                problems.append(f"{label}: connects a station to itself")
            if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist <= 0:
                problems.append(f"{label}: distance must be a positive number")
            elif dist > MAX_REASONABLE_DISTANCE_M:
                problems.append(f"{label}: distance {dist} m looks inaccurate")
            for name in (src, dst):
                if name in station_map and line not in station_map[name]:
                    problems.append(f"{label}: line '{line}' not listed for station '{name}'")

            key = (frozenset((src, dst)), line)
            if key in seen:
                problems.append(f"{label}: duplicate connection")
            seen.add(key)
            connected.update((src, dst))

        for name, lines in station_map.items():
            if lines and name not in connected:
                problems.append(f"station '{name}' has no connections")

        # Network connectivity.
        try:
            network = SubwayNetwork(self.data)
        except (ValueError, KeyError, TypeError) as exc:
            problems.append(f"network cannot be built: {exc}")
            return problems
        components = network.connected_components()
        if len(components) > 1:
            problems.append(f"network is split into {len(components)} disconnected components")
        return problems
