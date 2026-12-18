"""
Data management for the subway dataset.

Loads ``subway_data.json``, builds the ``SubwayNetwork``, and provides
update operations (adding lines, modifying stations, updating distances)
followed by optional saving back to disk.
"""

import json

from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork


class DataManager:
    """Manages the raw subway dataset and derived network.

    Attributes:
        data_path: Path of the JSON dataset file.
        data: The in-memory dataset dict (None until loaded).
    """

    def __init__(self, data_path=None):
        self.data_path = data_path or DATA_FILE_PATH
        self.data = None

    def load(self):
        """Load the dataset from disk and return it."""
        self.data = load_subway_data(self.data_path)
        return self.data

    def get_data(self):
        """Return the in-memory dataset, loading it first if necessary."""
        if self.data is None:
            self.load()
        return self.data

    def build_network(self):
        """Build a fresh ``SubwayNetwork`` from the current dataset."""
        return SubwayNetwork.from_data(self.get_data())

    def _find_station(self, name):
        """Return the station record with the given name, or None."""
        for station in self.get_data()["stations"]:
            if station["name"] == name:
                return station
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and segment distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        data = self.get_data()
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("A line cannot contain duplicate stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for distance in distances:
            if not isinstance(distance, int) or distance <= 0:
                raise ValueError("Distances must be positive integers (meters)")
        for station in data["stations"]:
            if line_name in station["lines"]:
                raise ValueError(f"Line '{line_name}' already exists")

        for name in station_names:
            station = self._find_station(name)
            if station is None:
                data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station["lines"]:
                station["lines"].append(line_name)

        for index, distance in enumerate(distances):
            data["connections"].append({
                "source": station_names[index],
                "dest": station_names[index + 1],
                "distance": distance,
                "line": line_name,
            })

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change the lines it serves.

        Args:
            old_name: Current official station name.
            new_name: Optional new name.
            add_lines: Lines to add to the station.
            remove_lines: Lines to remove from the station.

        Raises:
            ValueError: If the station is unknown, the new name is taken, or the
                station would be left without any line.
        """
        station = self._find_station(old_name)
        if station is None:
            raise ValueError(f"Station '{old_name}' does not exist")

        resulting_lines = [line for line in station["lines"] if line not in remove_lines]
        for line in add_lines:
            if line not in resulting_lines:
                resulting_lines.append(line)
        if not resulting_lines:
            raise ValueError("A station must keep at least one line")

        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            station["name"] = new_name
            for connection in self.get_data()["connections"]:
                if connection["source"] == old_name:
                    connection["source"] = new_name
                if connection["dest"] == old_name:
                    connection["dest"] = new_name

        station["lines"] = resulting_lines

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of existing connections between two stations.

        Args:
            source: One station name of the connection.
            dest: The other station name.
            distance: New distance in meters (positive integer).
            line: Optional line restriction.

        Returns:
            int: Number of connection records updated.

        Raises:
            ValueError: If the distance is invalid or no matching connection exists.
        """
        if not isinstance(distance, int) or distance <= 0:
            raise ValueError("Distance must be a positive integer (meters)")
        updated = 0
        for connection in self.get_data()["connections"]:
            same_pair = (
                (connection["source"] == source and connection["dest"] == dest)
                or (connection["source"] == dest and connection["dest"] == source)
            )
            if same_pair and (line is None or connection["line"] == line):
                connection["distance"] = distance
                updated += 1
        if updated == 0:
            raise ValueError(f"No connection found between '{source}' and '{dest}'")
        return updated

    def save(self, path=None):
        """Write the in-memory dataset to a JSON file."""
        target = path or self.data_path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.get_data(), handle, ensure_ascii=False, indent=2)
        return target
