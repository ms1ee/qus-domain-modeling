"""Data update mechanisms: add lines, modify stations and update distances.

Changes are applied to an in-memory copy of the dataset. The updated data can be
turned into a SubwayNetwork with to_network() or written back with save().
"""

import copy
import json

from data_loader import load_subway_data
from network import SubwayNetwork


class DataUpdateError(Exception):
    """Raised when a data update request is invalid."""


class SubwayDataManager:
    """Manage updates to the subway dataset.

    Attributes:
        data: the in-memory dataset dict ('stations' and 'connections').
    """

    def __init__(self, data):
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])

    @classmethod
    def from_file(cls, path):
        """Create a manager from a dataset file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _find_station(self, name):
        for station in self.data["stations"]:
            if station["name"] == name:
                return station
        return None

    @staticmethod
    def _validate_distance(distance):
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise DataUpdateError("Distance must be a positive number of meters")

    # ------------------------------------------------------------------
    # Update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: name of the new line (must not already exist).
            station_names: ordered list of station names (at least 2).
            distances: list of distances (meters) between consecutive stations.
            bidirectional: if True, also add the reverse connections.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise DataUpdateError("Line name must not be empty")
        if any(conn["line"] == line_name for conn in self.data["connections"]):
            raise DataUpdateError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise DataUpdateError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise DataUpdateError("Number of distances must be one less than number of stations")
        for dist in distances:
            self._validate_distance(dist)

        for name in station_names:
            station = self._find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station["lines"]:
                station["lines"].append(line_name)

        for index, dist in enumerate(distances):
            src, dst = station_names[index], station_names[index + 1]
            self.data["connections"].append(
                {"source": src, "dest": dst, "distance": dist, "line": line_name})
            if bidirectional:
                self.data["connections"].append(
                    {"source": dst, "dest": src, "distance": dist, "line": line_name})

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Args:
            old_name: current official station name.
            new_name: new name (optional).
            lines: replacement list of lines (optional).
        """
        station = self._find_station(old_name)
        if station is None:
            raise DataUpdateError(f"Station '{old_name}' does not exist")
        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise DataUpdateError(f"Station '{new_name}' already exists")
            station["name"] = new_name
            for conn in self.data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            station["lines"] = list(dict.fromkeys(lines))

    def update_distance(self, source, dest, distance, bidirectional=True):
        """Update the distance between two adjacent stations.

        Returns:
            int: number of connections updated.

        Raises:
            DataUpdateError: if no connection exists between the stations.
        """
        self._validate_distance(distance)
        updated = 0
        for conn in self.data["connections"]:
            if conn["source"] == source and conn["dest"] == dest:
                conn["distance"] = distance
                updated += 1
            elif bidirectional and conn["source"] == dest and conn["dest"] == source:
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise DataUpdateError(f"No connection exists between '{source}' and '{dest}'")
        return updated

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------
    def to_network(self):
        """Build a SubwayNetwork from the current in-memory data."""
        return SubwayNetwork(self.data)

    def save(self, path):
        """Write the current dataset to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
