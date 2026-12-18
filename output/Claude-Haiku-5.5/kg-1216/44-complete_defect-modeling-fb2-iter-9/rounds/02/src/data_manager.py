"""Data update mechanisms: adding lines, modifying stations and updating distances."""

import copy

from data_loader import DATA_FILE_PATH, save_subway_data
from network import build_network


def _clean(value, field):
    """Return a stripped, non-empty string or raise ValueError."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field}' must be a non-empty string")
    return value.strip()


class SubwayDataManager:
    """Mutable wrapper around the raw dataset dictionary.

    Changes are applied to an internal deep copy. Use ``build_network`` to get a
    fresh graph and ``save`` to persist the data.
    """

    def __init__(self, data):
        self._data = copy.deepcopy(data)
        self._data.setdefault("stations", [])
        self._data.setdefault("connections", [])

    @property
    def data(self):
        """The internal dataset dictionary."""
        return self._data

    def _find_station(self, name):
        """Return the station record with the given name, or None."""
        for record in self._data["stations"]:
            if record.get("name") == name:
                return record
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names on the line (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the line exists or the inputs are invalid.
        """
        line_name = _clean(line_name, "line_name")
        names = [_clean(name, "station name") for name in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        if any(conn.get("line") == line_name for conn in self._data["connections"]):
            raise ValueError(f"line '{line_name}' already exists")
        for distance in distances:
            if distance <= 0:
                raise ValueError("distances must be positive")

        for name in names:
            record = self._find_station(name)
            if record is None:
                self._data["stations"].append({"name": name, "lines": [line_name]})
            else:
                lines = record.setdefault("lines", [])
                if line_name not in lines:
                    lines.append(line_name)
        for source, dest, distance in zip(names, names[1:], distances):
            self._data["connections"].append({
                "source": source,
                "dest": dest,
                "distance": int(distance),
                "line": line_name,
            })

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        record = self._find_station(old_name)
        if record is None:
            raise KeyError(f"station '{old_name}' does not exist")
        if new_name is not None:
            new_name = _clean(new_name, "new_name")
            if new_name != old_name:
                if self._find_station(new_name) is not None:
                    raise ValueError(f"station '{new_name}' already exists")
                record["name"] = new_name
                for conn in self._data["connections"]:
                    if conn.get("source") == old_name:
                        conn["source"] = new_name
                    if conn.get("dest") == old_name:
                        conn["dest"] = new_name
        if lines is not None:
            record["lines"] = [_clean(line, "line") for line in lines]

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connection(s) between two stations.

        Args:
            source: One station name.
            dest: The other station name.
            distance: New distance in meters (positive).
            line: Optional line restriction.

        Returns:
            int: Number of connections updated.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is not positive.
        """
        if distance <= 0:
            raise ValueError("distance must be positive")
        count = 0
        for conn in self._data["connections"]:
            same_pair = {conn.get("source"), conn.get("dest")} == {source, dest}
            if same_pair and (line is None or conn.get("line") == line):
                conn["distance"] = int(distance)
                count += 1
        if count == 0:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        return count

    def build_network(self):
        """Build a SubwayNetwork from the current data."""
        return build_network(self._data)

    def save(self, path=DATA_FILE_PATH):
        """Persist the current data to a JSON file."""
        save_subway_data(self._data, path)
