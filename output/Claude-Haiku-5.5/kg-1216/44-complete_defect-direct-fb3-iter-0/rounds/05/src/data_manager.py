"""Data update mechanisms: add lines, modify stations and update distances."""

from data_loader import save_subway_data, DATA_FILE_PATH


def _clean(name):
    """Normalize whitespace in a name."""
    return " ".join(str(name).split())


class SubwayDataManager:
    """Modifies a raw subway dataset dictionary in place.

    Use ``save`` to persist the changes and rebuild a ``SubwayNetwork`` afterwards.
    """

    def __init__(self, data):
        self.data = data

    # ----------------------------------------------------------- helper access
    def _find_station(self, name):
        for station in self.data["stations"]:
            if _clean(station.get("name", "")) == name:
                return station
        return None

    def _station_exists(self, name):
        return self._find_station(name) is not None

    # ------------------------------------------------------------- operations
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line.
            distances: Distances in meters between consecutive stations
                (length must be ``len(station_names) - 1``).

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        line_name = _clean(line_name)
        station_names = [_clean(name) for name in station_names]
        if not line_name:
            raise ValueError("line name cannot be empty")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for conn in self.data["connections"]:
            if _clean(conn.get("line", "")) == line_name:
                raise ValueError(f"line '{line_name}' already exists")
        for distance in distances:
            if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
                raise ValueError("distances must be positive integers (meters)")

        for name in station_names:
            station = self._find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station.get("lines", []):
                station.setdefault("lines", []).append(line_name)

        for index, distance in enumerate(distances):
            self.data["connections"].append({
                "source": station_names[index],
                "dest": station_names[index + 1],
                "distance": distance,
                "line": line_name,
            })

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        old_name = _clean(old_name)
        station = self._find_station(old_name)
        if station is None:
            raise ValueError(f"station '{old_name}' does not exist")
        if new_name is not None:
            new_name = _clean(new_name)
            if new_name != old_name:
                if not new_name:
                    raise ValueError("new station name cannot be empty")
                if self._station_exists(new_name):
                    raise ValueError(f"station '{new_name}' already exists")
                station["name"] = new_name
                for conn in self.data["connections"]:
                    if _clean(conn.get("source", "")) == old_name:
                        conn["source"] = new_name
                    if _clean(conn.get("dest", "")) == old_name:
                        conn["dest"] = new_name
        if lines is not None:
            station["lines"] = [_clean(line) for line in lines]

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connections between two stations.

        Args:
            source: One endpoint station name (either direction is matched).
            dest: The other endpoint station name.
            distance: New distance in meters (positive integer).
            line: Optionally restrict the update to one line.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is invalid or no connection matches.
        """
        source = _clean(source)
        dest = _clean(dest)
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        count = 0
        for conn in self.data["connections"]:
            pair = {_clean(conn.get("source", "")), _clean(conn.get("dest", ""))}
            if pair != {source, dest}:
                continue
            if line is not None and _clean(conn.get("line", "")) != _clean(line):
                continue
            conn["distance"] = distance
            count += 1
        if count == 0:
            raise ValueError(f"no connection found between '{source}' and '{dest}'")
        return count

    def save(self, path=DATA_FILE_PATH):
        """Persist the dataset to a JSON file."""
        save_subway_data(self.data, path)
