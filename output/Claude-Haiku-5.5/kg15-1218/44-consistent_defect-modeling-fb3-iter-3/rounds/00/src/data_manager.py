"""
Data management module.

Provides integrity checks of the subway dataset and update operations
(adding lines, modifying stations, updating distances). After every update
the graph is rebuilt from the in-memory dataset.
"""

import json
from typing import Any, Dict, List, Optional, Tuple

from data_loader import DATA_FILE_PATH, build_graph, load_subway_data
from models import Graph

# Main lines that must be represented in the dataset (PRD section 4.1).
REQUIRED_MAIN_LINES = (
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

# Plausible range for a single inter-station distance in meters.
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 5000


class DataManager:
    """
    Manages the subway dataset and the graph built from it.

    Attributes:
        source_file: Path of the dataset file.
        last_check_result: Textual summary of the last integrity check.
    """

    def __init__(self, source_file: str = DATA_FILE_PATH) -> None:
        self.source_file = source_file
        self._data: Dict[str, Any] = load_subway_data(source_file)
        self._graph: Graph = build_graph(self._data)
        self.last_check_result = ""

    @property
    def graph(self) -> Graph:
        """The current subway graph."""
        return self._graph

    @property
    def data(self) -> Dict[str, Any]:
        """The raw dataset dictionary."""
        return self._data

    def _rebuild(self) -> None:
        """Rebuild the graph from the in-memory dataset."""
        self._graph = build_graph(self._data)

    # ----- integrity checks ---------------------------------------------------
    def check_integrity(self) -> Tuple[bool, List[str]]:
        """
        Run the data integrity checks.

        Checks performed:
            - coverage of main lines and of line affiliation of every station
            - duplicate station names
            - connection endpoints exist and are served by the connection line
            - distance accuracy (positive and within a plausible range)
            - network connectivity

        Returns:
            (passed, issues) where issues is a list of human-readable problems.
        """
        issues: List[str] = []
        stations = self._data.get("stations", [])
        connections = self._data.get("connections", [])

        station_lines: Dict[str, List[str]] = {}
        seen = set()
        for entry in stations:
            name = entry.get("name")
            if name in seen:
                issues.append(f"Coverage: duplicate station '{name}'")
            seen.add(name)
            station_lines[name] = list(entry.get("lines", []) or [])
            if not station_lines[name]:
                issues.append(f"Coverage: station '{name}' has no line affiliation")

        all_lines = set()
        for lines in station_lines.values():
            all_lines.update(lines)
        for line in REQUIRED_MAIN_LINES:
            if line not in all_lines:
                issues.append(f"Coverage: main line '{line}' has no stations in the dataset")

        for conn in connections:
            source = conn.get("source")
            dest = conn.get("dest")
            line = conn.get("line")
            distance = conn.get("distance")
            label = f"{source} -> {dest} ({line})"
            if source not in station_lines or dest not in station_lines:
                issues.append(f"Connection: unknown station in {label}")
                continue
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                issues.append(f"Accuracy: invalid distance in {label}")
            elif distance < MIN_PLAUSIBLE_DISTANCE_M or distance > MAX_PLAUSIBLE_DISTANCE_M:
                issues.append(f"Accuracy: suspicious distance {distance} m in {label}")
            for endpoint in (source, dest):
                if line not in station_lines[endpoint]:
                    issues.append(f"Connection: line '{line}' is not served by station '{endpoint}'")

        # Connectivity of the rebuilt graph.
        try:
            graph = build_graph(self._data)
            vertices = graph.vertices()
            if vertices:
                seen_nodes = {vertices[0]}
                stack = [vertices[0]]
                while stack:
                    node = stack.pop()
                    for edge in graph.adjacent(node):
                        if edge.dest not in seen_nodes:
                            seen_nodes.add(edge.dest)
                            stack.append(edge.dest)
                for vertex in vertices:
                    if vertex not in seen_nodes:
                        issues.append(
                            f"Connectivity: station '{graph.name_of(vertex)}' is unreachable from the network"
                        )
        except (ValueError, KeyError) as exc:
            issues.append(f"Connectivity: graph cannot be built ({exc})")

        passed = not issues
        if passed:
            self.last_check_result = "PASSED: no integrity issues found"
        else:
            self.last_check_result = f"FAILED: {len(issues)} issue(s) found"
        return passed, issues

    # ----- update operations --------------------------------------------------
    def add_line(self, line_name: str, station_names: List[str], distances: List[int]) -> None:
        """
        Add a new line with an ordered list of stations and the distances between them.

        Raises:
            ValueError: On invalid input or if the line already exists.
        """
        if not line_name or not line_name.strip():
            raise ValueError("Line name must not be empty")
        line_name = line_name.strip()
        existing_lines = {line for s in self._data["stations"] for line in s.get("lines", [])}
        if line_name in existing_lines:
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise ValueError(f"Invalid distance: {distance}")

        by_name = {s["name"]: s for s in self._data["stations"]}
        for name in station_names:
            if name in by_name:
                if line_name not in by_name[name].setdefault("lines", []):
                    by_name[name]["lines"].append(line_name)
            else:
                entry = {"name": name, "lines": [line_name]}
                self._data["stations"].append(entry)
                by_name[name] = entry

        for index, distance in enumerate(distances):
            self._data["connections"].append(
                {
                    "source": station_names[index],
                    "dest": station_names[index + 1],
                    "distance": int(distance),
                    "line": line_name,
                }
            )
        self._rebuild()

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[List[str]] = None,
    ) -> None:
        """
        Rename a station and/or replace its line list.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        entry = next((s for s in self._data["stations"] if s["name"] == old_name), None)
        if entry is None:
            raise KeyError(f"Station '{old_name}' does not exist")
        if new_name and new_name != old_name:
            if any(s["name"] == new_name for s in self._data["stations"]):
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self._data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            unique: List[str] = []
            for line in lines:
                if line not in unique:
                    unique.append(str(line))
            entry["lines"] = unique
        self._rebuild()

    def update_distance(self, a: str, b: str, distance: int, line: Optional[str] = None) -> int:
        """
        Update the distance between two adjacent stations in both listed directions.

        Returns:
            Number of connection records updated.

        Raises:
            ValueError: If the distance is invalid.
            KeyError: If no connection exists between the two stations.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        count = 0
        for conn in self._data["connections"]:
            pair = {conn["source"], conn["dest"]}
            if pair == {a, b} and (line is None or conn["line"] == line):
                conn["distance"] = int(distance)
                count += 1
        if count == 0:
            raise KeyError(f"No connection between '{a}' and '{b}'")
        self._rebuild()
        return count

    def save(self, path: Optional[str] = None) -> str:
        """
        Write the current dataset to a JSON file.

        Returns:
            The path written to.
        """
        target = path or self.source_file
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)
        return target
