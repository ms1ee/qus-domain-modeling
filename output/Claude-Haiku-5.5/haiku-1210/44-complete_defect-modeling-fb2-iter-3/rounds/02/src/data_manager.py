"""Data management: loading, updating (lines, stations, distances) and saving."""
from __future__ import annotations

import copy
import json

from data_loader import DATA_FILE_PATH, load_subway_data
from models import SubwayNetwork


class SubwayDataManager:
    """Maintains the raw subway dataset and provides update operations.

    The manager works on a deep copy of the dataset. Call ``build_network``
    after updates to obtain a fresh ``SubwayNetwork``.
    """

    def __init__(self, data: dict, path: str | None = None):
        self.data = copy.deepcopy(data)
        self.path = path or DATA_FILE_PATH

    @classmethod
    def from_file(cls, path: str | None = None) -> "SubwayDataManager":
        """Create a manager by loading a dataset file."""
        target = path or DATA_FILE_PATH
        return cls(load_subway_data(target), target)

    def build_network(self) -> SubwayNetwork:
        """Build a ``SubwayNetwork`` from the current dataset."""
        return SubwayNetwork(self.data, data_source=self.path)

    # ----- helpers -------------------------------------------------------
    def _find_station(self, name: str) -> dict | None:
        for entry in self.data.get("stations", []):
            if entry.get("name") == name:
                return entry
        return None

    def _find_connections(self, station_a: str, station_b: str, line=None) -> list[dict]:
        pair = {station_a, station_b}
        result = []
        for conn in self.data.get("connections", []):
            if {conn.get("source"), conn.get("dest")} == pair:
                if line is None or conn.get("line") == line:
                    result.append(conn)
        return result

    # ----- updates -------------------------------------------------------
    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line with its ordered stations and segment distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line (at least 2).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On invalid input or if the line already exists.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must equal stations minus one")
        for d in distances:
            if int(d) <= 0:
                raise ValueError("distances must be positive")

        for name in station_names:
            entry = self._find_station(name)
            if entry is None:
                self.data.setdefault("stations", []).append(
                    {"name": name, "lines": [line_name]})
            elif line_name not in entry.get("lines", []):
                entry.setdefault("lines", []).append(line_name)

        connections = self.data.setdefault("connections", [])
        for i, distance in enumerate(distances):
            connections.append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": int(distance),
                "line": line_name,
            })

    def modify_station(self, old_name: str, new_name: str | None = None,
                       lines: list[str] | None = None) -> None:
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        entry = self._find_station(old_name)
        if entry is None:
            raise KeyError(f"station '{old_name}' does not exist")
        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = [str(x).strip() for x in lines if str(x).strip()]

    def update_distance(self, station_a: str, station_b: str, distance: int,
                        line: str | None = None) -> None:
        """Update the distance of the connection(s) between two stations.

        Raises:
            ValueError: If the distance is not positive.
            KeyError: If no matching connection exists.
        """
        value = int(round(distance))
        if value <= 0:
            raise ValueError("distance must be positive")
        matches = self._find_connections(station_a, station_b, line)
        if not matches:
            raise KeyError(f"no connection between '{station_a}' and '{station_b}'")
        for conn in matches:
            conn["distance"] = value

    def line_names(self) -> list[str]:
        """Return all line names in the dataset."""
        names: set[str] = set()
        for entry in self.data.get("stations", []):
            names.update(entry.get("lines", []))
        for conn in self.data.get("connections", []):
            if conn.get("line"):
                names.add(conn["line"])
        return sorted(names)

    def save(self, path: str | None = None) -> None:
        """Write the dataset to a JSON file."""
        target = path or self.path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
