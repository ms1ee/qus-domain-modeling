"""Data update mechanisms for the subway dataset.

DataManager works on an in-memory copy of the dataset and supports adding new
lines, modifying station information, updating distances, saving the data,
and building a fresh SubwayNetwork from the updated data.
"""

import copy
import datetime

from data_loader import DATA_FILE_PATH, save_subway_data
from network import SubwayNetwork


class DataManager:
    """Manages the Beijing Subway dataset.

    Attributes:
        data: the dataset dictionary (stations and connections).
        data_source: path the dataset is loaded from and saved to.
        last_updated: date of the most recent modification.
    """

    def __init__(self, data, data_source=DATA_FILE_PATH):
        if not isinstance(data, dict):
            raise ValueError("Dataset must be a dictionary")
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])
        self.data_source = data_source
        self.last_updated = datetime.date.today()

    # ----------------------------------------------------------------- helpers
    def _touch(self):
        self.last_updated = datetime.date.today()

    def _find_station(self, name):
        for entry in self.data["stations"]:
            if entry.get("name") == name:
                return entry
        return None

    def all_line_names(self):
        """Return the set of line names known to the dataset."""
        lines = set()
        for entry in self.data["stations"]:
            lines.update(entry.get("lines", []))
        for conn in self.data["connections"]:
            lines.add(conn.get("line"))
        return lines

    def _ensure_station(self, name, line):
        entry = self._find_station(name)
        if entry is None:
            entry = {"name": name, "lines": []}
            self.data["stations"].append(entry)
        if line not in entry["lines"]:
            entry["lines"].append(line)
        return entry

    # ------------------------------------------------------------- operations
    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered station sequence with segment distances in meters.

        Existing stations are reused (and gain the new line); missing stations are created.
        """
        line_name = str(line_name).strip()
        station_names = [str(name).strip() for name in station_names]
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.all_line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A new line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("A line must not list the same station twice")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for distance in distances:
            if distance <= 0:
                raise ValueError("Distances must be positive")

        for name in station_names:
            self._ensure_station(name, line_name)
        for (src, dst), distance in zip(zip(station_names, station_names[1:]), distances):
            self.data["connections"].append(
                {"source": src, "dest": dst, "distance": int(distance), "line": line_name}
            )
        self._touch()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines."""
        entry = self._find_station(old_name)
        if entry is None:
            raise KeyError(f"Station '{old_name}' does not exist")
        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = [str(line) for line in lines]
        self._touch()
        return entry

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance (meters) of the connection between two adjacent stations."""
        if distance <= 0:
            raise ValueError("Distance must be positive")
        for conn in self.data["connections"]:
            pair = {conn.get("source"), conn.get("dest")}
            if pair == {station_a, station_b} and (line is None or conn.get("line") == line):
                conn["distance"] = int(distance)
                self._touch()
                return conn
        raise KeyError(f"No connection between '{station_a}' and '{station_b}'")

    def save(self, path=None):
        """Write the dataset to disk (defaults to the original data source)."""
        save_subway_data(self.data, path or self.data_source)

    def build_network(self):
        """Build a fresh SubwayNetwork from the current dataset."""
        return SubwayNetwork(self.data, data_file=self.data_source)
