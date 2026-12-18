"""Management of the subway network data.

``DataManager`` loads the JSON dataset, keeps the raw data editable (add
lines, rename or modify stations, update distances), maintains the station
name <-> number mapping, and builds the ``Graph`` used by path search.
"""

import json
import os

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph, StationNotFoundError, normalize_name


class DataManager:
    """Owns the subway dataset and the graph built from it.

    Attributes:
        data_source_path: Path of the JSON file the data was loaded from.
        data: The raw dataset dictionary (``stations`` and ``connections``).
        station_to_number: dict mapping official station name -> station number.
        number_to_station: list mapping station number -> official station name.
        graph: The current ``Graph`` instance.
    """

    def __init__(self, data_source_path=DATA_FILE_PATH):
        self.data_source_path = data_source_path
        self.data = load_subway_data(data_source_path)
        self._ensure_schema()
        self.station_to_number = {}
        self.number_to_station = []
        self._name_index = {}
        self.graph = Graph()
        self.rebuild()

    # ------------------------------------------------------------------ #
    # Building
    # ------------------------------------------------------------------ #
    def _ensure_schema(self):
        """Make sure the raw data has the expected structure."""
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])
        for entry in self.data["stations"]:
            entry.setdefault("lines", [])

    def rebuild(self):
        """Rebuild station numbering, name index and graph from the raw data."""
        names = []
        lines_map = {}

        for entry in self.data["stations"]:
            name = entry["name"]
            if name not in lines_map:
                names.append(name)
                lines_map[name] = []
            for line in entry.get("lines", []):
                if line not in lines_map[name]:
                    lines_map[name].append(line)

        for connection in self.data["connections"]:
            for key in ("source", "dest"):
                endpoint = connection[key]
                if endpoint not in lines_map:
                    names.append(endpoint)
                    lines_map[endpoint] = []
                if connection["line"] not in lines_map[endpoint]:
                    lines_map[endpoint].append(connection["line"])

        self.station_to_number = {name: index for index, name in enumerate(names)}
        self.number_to_station = list(names)
        self._name_index = {normalize_name(name): name for name in names}

        graph = Graph()
        for name in names:
            graph.set_station_lines(name, lines_map[name])
            graph.add_vertex(self.station_to_number[name])
        for connection in self.data["connections"]:
            if connection["source"] == connection["dest"]:
                continue  # invalid self-loops are reported by the integrity checker
            graph.add_edge(
                Edge(
                    self.station_to_number[connection["source"]],
                    self.station_to_number[connection["dest"]],
                    connection["distance"],
                    connection["line"],
                )
            )
        self.graph = graph

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number.keys())

    def lines(self):
        """Return all distinct line names, sorted."""
        found = set()
        for entry in self.data["stations"]:
            found.update(entry.get("lines", []))
        for connection in self.data["connections"]:
            found.add(connection["line"])
        return sorted(found)

    def stations_on_line(self, line):
        """Return the official station names served by ``line``."""
        target = normalize_name(line)
        result = set()
        for name, lines in self.graph.station_lines.items():
            if any(normalize_name(item) == target for item in lines):
                result.add(name)
        return sorted(result)

    def standardize_station_name(self, text):
        """Map user text to the official station name (case/space insensitive).

        Returns:
            str or None: Official name, or None if no station matches.
        """
        if text is None:
            return None
        return self._name_index.get(normalize_name(text))

    def number_of(self, name):
        """Return the station number of an official station name.

        Raises:
            StationNotFoundError: If the name is unknown.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    # ------------------------------------------------------------------ #
    # Updates
    # ------------------------------------------------------------------ #
    def _find_station_entry(self, name):
        for entry in self.data["stations"]:
            if entry["name"] == name:
                return entry
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new subway line with its ordered stations and distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name cannot be empty")
        if normalize_name(line_name) in {normalize_name(line) for line in self.lines()}:
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise ValueError("Distances must be positive numbers")

        resolved = []
        for raw in station_names:
            official = self.standardize_station_name(raw) or str(raw).strip()
            resolved.append(official)
        if len({normalize_name(name) for name in resolved}) != len(resolved):
            raise ValueError("Station names on a line must be unique")

        for name in resolved:
            entry = self._find_station_entry(name)
            if entry is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for index, distance in enumerate(distances):
            self.data["connections"].append(
                {
                    "source": resolved[index],
                    "dest": resolved[index + 1],
                    "distance": int(distance),
                    "line": line_name,
                }
            )
        self.rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or served lines.

        Raises:
            StationNotFoundError: If the station does not exist.
            ValueError: If the new name already exists.
        """
        official = self.standardize_station_name(name)
        if official is None:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        entry = self._find_station_entry(official)
        if lines is not None:
            entry["lines"] = [str(line) for line in lines]
        if new_name is not None and new_name.strip() and new_name.strip() != official:
            target = new_name.strip()
            if self.standardize_station_name(target) is not None:
                raise ValueError(f"Station '{target}' already exists")
            entry["name"] = target
            for connection in self.data["connections"]:
                if connection["source"] == official:
                    connection["source"] = target
                if connection["dest"] == official:
                    connection["dest"] = target
        self.rebuild()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance between two directly connected stations.

        Raises:
            StationNotFoundError: If a station does not exist.
            ValueError: If the distance is invalid or no connection matches.
        """
        first = self.standardize_station_name(station_a)
        second = self.standardize_station_name(station_b)
        if first is None:
            raise StationNotFoundError(f"Station '{station_a}' does not exist")
        if second is None:
            raise StationNotFoundError(f"Station '{station_b}' does not exist")
        if first == second:
            raise ValueError("Both stations must be different")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("Distance must be a positive number")

        matched = 0
        for connection in self.data["connections"]:
            pair = {connection["source"], connection["dest"]}
            if pair == {first, second} and (line is None or normalize_name(connection["line"]) == normalize_name(line)):
                connection["distance"] = int(distance)
                matched += 1
        if matched == 0:
            raise ValueError(f"No connection found between '{first}' and '{second}'")
        self.rebuild()

    def save(self, path=None):
        """Write the current dataset to a JSON file and return the path used."""
        target = path or self.data_source_path
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
        return target
