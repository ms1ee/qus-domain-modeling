"""Data management: loading, updating and saving the subway dataset.

Supports adding lines, modifying stations (rename / line membership) and
updating inter-station distances. Every change rebuilds the in-memory
``SubwayNetwork`` so that queries always see current data.
"""

import copy
import json
from datetime import datetime

from data_loader import DATA_FILE_PATH, load_subway_data
from models import SubwayNetwork


def _is_positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class DataManager:
    """Manages the raw subway dataset and the derived network.

    Attributes:
        source_file: Path of the dataset file.
        last_updated: ISO timestamp of the last (re)build of the network.
        network: The current ``SubwayNetwork``.
    """

    def __init__(self, source_file=DATA_FILE_PATH, data=None):
        self.source_file = source_file
        if data is not None:
            self._data = copy.deepcopy(data)
        else:
            self._data = load_subway_data(source_file)
        self._data.setdefault("stations", [])
        self._data.setdefault("connections", [])
        self.last_updated = None
        self.network = None
        self._rebuild()

    def _rebuild(self) -> None:
        self.network = SubwayNetwork(self._data, data_source_path=self.source_file)
        self.last_updated = datetime.now().isoformat(timespec="seconds")

    @property
    def data(self) -> dict:
        """A deep copy of the raw dataset."""
        return copy.deepcopy(self._data)

    def _find_station_entry(self, name):
        for entry in self._data["stations"]:
            if entry.get("name") == name:
                return entry
        return None

    def add_line(self, line_name, station_names, distances) -> None:
        """Add a new line with its ordered stations and segment distances.

        Stations not yet in the dataset are created. Existing stations gain
        the new line in their line list.

        Args:
            line_name: Name of the new line (must be unique).
            station_names: Ordered station names along the line (at least 2).
            distances: Positive integer distances (meters) between consecutive
                stations; must have ``len(station_names) - 1`` items.

        Raises:
            ValueError: On invalid or duplicate input.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.network.lines:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [name.strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("Station names on a line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for distance in distances:
            if not _is_positive_int(distance):
                raise ValueError("Distances must be positive integers (meters)")

        for name in names:
            entry = self._find_station_entry(name)
            if entry is None:
                entry = {"name": name, "lines": []}
                self._data["stations"].append(entry)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for source, dest, distance in zip(names, names[1:], distances):
            self._data["connections"].append(
                {"source": source, "dest": dest, "distance": distance, "line": line_name}
            )
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None) -> None:
        """Rename a station and/or replace its line membership.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        entry = self._find_station_entry(old_name)
        if entry is None:
            raise KeyError(f"Station '{old_name}' does not exist")
        if new_name and new_name.strip() and new_name.strip() != old_name:
            new_name = new_name.strip()
            if self._find_station_entry(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self._data["connections"]:
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = list(lines)
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None) -> int:
        """Update the distance between two directly connected stations.

        Args:
            source: One station name.
            dest: The other station name.
            distance: New positive integer distance in meters.
            line: Optionally restrict the update to connections of this line.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is not a positive integer.
            KeyError: If no matching connection exists.
        """
        if not _is_positive_int(distance):
            raise ValueError("Distance must be a positive integer (meters)")
        updated = 0
        for conn in self._data["connections"]:
            pair = {conn.get("source"), conn.get("dest")}
            if pair == {source, dest} and (line is None or conn.get("line") == line):
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        self._rebuild()
        return updated

    def save(self, path=None) -> str:
        """Write the current dataset to a JSON file and return the path used."""
        target = path or self.source_file
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)
        return target
