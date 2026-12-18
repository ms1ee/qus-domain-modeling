"""Data management: loading, updating (lines, stations, distances) and saving the dataset."""

from datetime import datetime

from data_loader import load_subway_data, save_subway_data
from integrity_checker import IntegrityChecker
from network import SubwayNetwork


class DataManager:
    """Manages the subway dataset loaded from subway_data.json.

    Attributes:
        source_file: Path of the JSON data file.
        data: The in-memory dataset dictionary.
        last_loaded_at: Timestamp of the last successful load.
    """

    def __init__(self, source_file):
        self.source_file = source_file
        self.data = {"stations": [], "connections": []}
        self.last_loaded_at = None

    def load(self):
        """Load the dataset from the source file and return it."""
        self.data = load_subway_data(self.source_file)
        self.last_loaded_at = datetime.now()
        return self.data

    def save(self):
        """Persist the in-memory dataset to the source file."""
        save_subway_data(self.data, self.source_file)

    def build_network(self):
        """Build a SubwayNetwork from the current dataset."""
        return SubwayNetwork.from_data(self.data)

    def check_integrity(self):
        """Run the integrity checker on the current dataset and return its result."""
        checker = IntegrityChecker(self.data)
        checker.run()
        return checker

    def _station_entry(self, name):
        for station in self.data["stations"]:
            if station.get("name") == name:
                return station
        return None

    def line_exists(self, line_name):
        """Return True if a line name appears in any station or connection."""
        for station in self.data["stations"]:
            if line_name in station.get("lines", []):
                return True
        for conn in self.data["connections"]:
            if conn.get("line") == line_name:
                return True
        return False

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence and segment distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: if the input is inconsistent or the line already exists.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name cannot be empty")
        if self.line_exists(line_name):
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station sequence contains duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                raise ValueError("distances must be positive integers (meters)")

        for name in station_names:
            entry = self._station_entry(name)
            if entry is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry.setdefault("lines", []):
                entry["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self.data["connections"].append(
                {
                    "source": station_names[index],
                    "dest": station_names[index + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its line affiliations.

        Raises:
            KeyError: if the station does not exist.
            ValueError: if the new name is already used.
        """
        entry = self._station_entry(old_name)
        if entry is None:
            raise KeyError(f"station '{old_name}' does not exist")

        if new_name and new_name != old_name:
            if self._station_entry(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name

        lines = entry.setdefault("lines", [])
        for line in add_lines:
            if line not in lines:
                lines.append(line)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)
        return entry

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connection(s) between two stations.

        Args:
            source: One endpoint station name.
            dest: The other endpoint station name.
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict which connection is updated.

        Returns:
            Number of connections updated.

        Raises:
            ValueError: if the distance is invalid.
            KeyError: if no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        matches = []
        for conn in self.data["connections"]:
            same_pair = (
                (conn.get("source") == source and conn.get("dest") == dest)
                or (conn.get("source") == dest and conn.get("dest") == source)
            )
            if same_pair and (line is None or conn.get("line") == line):
                matches.append(conn)
        if not matches:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = distance
        return len(matches)
