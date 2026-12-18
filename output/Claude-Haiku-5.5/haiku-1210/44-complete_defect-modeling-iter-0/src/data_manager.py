"""Update operations on the subway dataset: add lines, edit stations, edit distances."""

import copy

from data_loader import save_subway_data


class DataManager:
    """In-memory editor for the subway dataset.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.
            A deep copy is kept, so the caller's object is not modified.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError("data must be a dictionary")
        self._data = copy.deepcopy(data)
        self._data.setdefault("stations", [])
        self._data.setdefault("connections", [])

    @property
    def data(self):
        """The current dataset dictionary."""
        return self._data

    def list_lines(self):
        """Return a sorted list of all line names in the dataset."""
        lines = set()
        for st in self._data["stations"]:
            lines.update(st.get("lines", []))
        for conn in self._data["connections"]:
            lines.add(conn["line"])
        return sorted(lines)

    def _station_map(self):
        return {st["name"]: st for st in self._data["stations"]}

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered list of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered station names along the line (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On duplicate line, invalid lengths or invalid distances.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name cannot be empty")
        if line in self.list_lines():
            raise ValueError(f"line '{line}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise ValueError("distances must be positive numbers")

        stations = self._station_map()
        for name in station_names:
            if name not in stations:
                entry = {"name": name, "lines": []}
                self._data["stations"].append(entry)
                stations[name] = entry
            if line not in stations[name]["lines"]:
                stations[name]["lines"].append(line)

        for a, b, d in zip(station_names, station_names[1:], distances):
            self._data["connections"].append(
                {"source": a, "dest": b, "distance": int(d), "line": line}
            )

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or served lines.

        Args:
            name: Current station name.
            new_name: Optional new name; connections are updated accordingly.
            lines: Optional replacement list of served lines.

        Raises:
            ValueError: If the station is unknown or the new name is taken.
        """
        stations = self._station_map()
        if name not in stations:
            raise ValueError(f"station '{name}' does not exist")
        entry = stations[name]
        if lines is not None:
            entry["lines"] = list(dict.fromkeys(str(x) for x in lines))
        if new_name and new_name != name:
            if new_name in stations:
                raise ValueError(f"station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self._data["connections"]:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of every connection between two stations.

        Args:
            source: One endpoint station name.
            dest: The other endpoint station name.
            distance: New distance in meters (positive).
            line: Optional line name to restrict the update.

        Raises:
            ValueError: If the distance is invalid or no connection matches.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number")
        matched = 0
        for conn in self._data["connections"]:
            pair = {conn["source"], conn["dest"]} == {source, dest}
            if pair and (line is None or conn["line"] == line):
                conn["distance"] = int(distance)
                matched += 1
        if matched == 0:
            raise ValueError(f"no connection between '{source}' and '{dest}'")
        return matched

    def save(self, path):
        """Persist the dataset to a JSON file."""
        save_subway_data(self._data, path)
