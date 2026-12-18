"""Data update mechanisms: adding lines, modifying stations, updating distances.

All operations work on the dataset dict returned by data_loader.load_subway_data.
Changes are kept in memory until save() is called.
"""

from .data_loader import DATA_FILE_PATH, save_subway_data
from .network import clean_name


class DataManager:
    """Maintains the raw subway dataset and offers safe update operations."""

    def __init__(self, data):
        self.data = data
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])

    # ------------------------------------------------------------------ helpers
    def _find_station(self, name):
        """Return the station entry dict with the given name, or None."""
        for entry in self.data["stations"]:
            if entry.get("name") == name:
                return entry
        return None

    def line_exists(self, line_name):
        """Return True if any station or connection already uses this line name."""
        for entry in self.data["stations"]:
            if line_name in entry.get("lines", []):
                return True
        for conn in self.data["connections"]:
            if conn.get("line") == line_name:
                return True
        return False

    # --------------------------------------------------------------- operations
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: name of the new line (must not exist yet).
            station_names: ordered list of station names on the line (>= 2).
            distances: list of integer distances in meters between consecutive stations.
        Unknown stations are created automatically.
        """
        line_name = clean_name(line_name)
        if not line_name:
            raise ValueError("Line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        if self.line_exists(line_name):
            raise ValueError(f"Line '{line_name}' already exists")
        names = [clean_name(n) for n in station_names]
        for value in distances:
            if not isinstance(value, (int, float)) or value <= 0:
                raise ValueError("Distances must be positive numbers")

        for name in names:
            entry = self._find_station(name)
            if entry is None:
                entry = {"name": name, "lines": []}
                self.data["stations"].append(entry)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for i, distance in enumerate(distances):
            self.data["connections"].append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": int(distance),
                "line": line_name,
            })

    def modify_station(self, name, lines=None, new_name=None):
        """Modify a station's line list and/or rename it.

        Raises KeyError if the station does not exist, ValueError if the new name is taken.
        """
        entry = self._find_station(name)
        if entry is None:
            raise KeyError(f"Station '{name}' does not exist")
        if lines is not None:
            entry["lines"] = [clean_name(line) for line in lines]
        if new_name is not None:
            new_name = clean_name(new_name)
            if new_name != name and self._find_station(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == name:
                    conn["source"] = new_name
                if conn.get("dest") == name:
                    conn["dest"] = new_name

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of every connection between two adjacent stations.

        Returns the number of connections updated. Raises ValueError if none match.
        """
        if not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number")
        updated = 0
        for conn in self.data["connections"]:
            pair = (conn.get("source"), conn.get("dest"))
            if pair not in ((source, dest), (dest, source)):
                continue
            if line is not None and conn.get("line") != line:
                continue
            conn["distance"] = int(distance)
            updated += 1
        if updated == 0:
            raise ValueError(f"No connection found between '{source}' and '{dest}'")
        return updated

    def to_dict(self):
        """Return the underlying dataset dict."""
        return self.data

    def save(self, path=DATA_FILE_PATH):
        """Persist the dataset to disk."""
        save_subway_data(self.data, path)
