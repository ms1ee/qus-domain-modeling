"""Data management for the subway dataset.

The DataManager owns the raw dataset dictionary, rebuilds the
SubwayNetwork after every update, and offers update operations: adding a
new line, modifying stations and updating distances. Every update is
transactional: if the rebuilt network is invalid, the previous data is
restored.
"""

import copy
import json

from data_loader import DATA_FILE_PATH, load_subway_data
from integrity import DataIntegrityChecker
from network import SubwayNetwork, normalize_name


def _positive_int(value):
    """Convert a value to a positive integer distance in meters."""
    if isinstance(value, bool):
        raise ValueError(f"Invalid distance {value!r}")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid distance {value!r}") from exc
    if number <= 0:
        raise ValueError(f"Distance must be positive, got {value!r}")
    return number


def _find_raw_station(data, name):
    """Return the raw station entry with the given exact name, or None."""
    for entry in data["stations"]:
        if str(entry.get("name", "")).strip() == name:
            return entry
    return None


class DataManager:
    """Loads, validates, updates and saves the subway dataset.

    Attributes:
        data_file_path: Path of the data file.
        raw_data: The dataset dictionary.
        network: The SubwayNetwork built from raw_data.
        checker: The DataIntegrityChecker used by run_integrity_check.
    """

    def __init__(self, data_file_path=DATA_FILE_PATH):
        self.data_file_path = data_file_path
        self.raw_data = load_subway_data(data_file_path)
        self.checker = DataIntegrityChecker()
        self.network = self._build()

    def _build(self):
        """Build a SubwayNetwork from the current raw data."""
        return SubwayNetwork.from_data(self.raw_data, source_file=str(self.data_file_path))

    def run_integrity_check(self):
        """Run all data integrity checks on the current data."""
        return self.checker.run(self.raw_data, self.network)

    def _apply(self, mutate):
        """Apply a mutation to the raw data and rebuild the network transactionally."""
        snapshot = copy.deepcopy(self.raw_data)
        try:
            mutate(self.raw_data)
            self.network = self._build()
        except Exception:
            self.raw_data = snapshot
            self.network = self._build()
            raise

    def add_line(self, line_name, station_names, distances):
        """Add a new line.

        Args:
            line_name: Name of the new line, e.g. "Line 19".
            station_names: Ordered list of station names served by the line.
            distances: Distances in meters between consecutive stations (len = stations - 1).

        Raises:
            ValueError: If the line already exists or the input is invalid.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name cannot be empty")
        if self.network.resolve_line_name(line_name) is not None:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        distance_values = [_positive_int(d) for d in distances]

        def mutate(data):
            index = {str(s.get("name", "")).strip(): s for s in data["stations"]}
            for name in names:
                if name in index:
                    entry_lines = index[name].setdefault("lines", [])
                    if line_name not in entry_lines:
                        entry_lines.append(line_name)
                else:
                    entry = {"name": name, "lines": [line_name]}
                    data["stations"].append(entry)
                    index[name] = entry
            for i in range(len(names) - 1):
                data["connections"].append(
                    {
                        "source": names[i],
                        "dest": names[i + 1],
                        "distance": distance_values[i],
                        "line": line_name,
                    }
                )

        self._apply(mutate)

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change the lines it serves.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        canonical = self.network.resolve_station_name(old_name)
        if canonical is None:
            raise ValueError(f"Station '{old_name}' does not exist")
        new_name = str(new_name).strip() if new_name else None
        if new_name and new_name != canonical and self.network.resolve_station_name(new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")

        def mutate(data):
            entry = _find_raw_station(data, canonical)
            if entry is None:
                raise ValueError(f"Station '{canonical}' not found in data")
            if new_name and new_name != canonical:
                entry["name"] = new_name
                for conn in data["connections"]:
                    if str(conn.get("source", "")).strip() == canonical:
                        conn["source"] = new_name
                    if str(conn.get("dest", "")).strip() == canonical:
                        conn["dest"] = new_name
            lines = entry.setdefault("lines", [])
            for line in add_lines:
                line = str(line).strip()
                if line and line not in lines:
                    lines.append(line)
            for line in remove_lines:
                line = str(line).strip()
                if line in lines:
                    lines.remove(line)

        self._apply(mutate)

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Raises:
            ValueError: If either station is unknown, the distance is invalid,
                or no matching connection exists.
        """
        value = _positive_int(distance)
        src = self.network.resolve_station_name(source)
        dst = self.network.resolve_station_name(dest)
        if src is None:
            raise ValueError(f"Station '{source}' does not exist")
        if dst is None:
            raise ValueError(f"Station '{dest}' does not exist")
        line_filter = self.network.resolve_line_name(line) if line else None
        if line and line_filter is None:
            raise ValueError(f"Line '{line}' does not exist")

        def mutate(data):
            matched = 0
            for conn in data["connections"]:
                pair = {str(conn.get("source", "")).strip(), str(conn.get("dest", "")).strip()}
                if pair == {src, dst} and (line_filter is None or conn.get("line") == line_filter):
                    conn["distance"] = value
                    matched += 1
            if matched == 0:
                raise ValueError(f"No connection found between '{src}' and '{dst}'")

        self._apply(mutate)

    def save(self, path=None):
        """Write the current dataset to a JSON file and return the path used."""
        target = path or self.data_file_path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.raw_data, handle, ensure_ascii=False, indent=2)
        return target
