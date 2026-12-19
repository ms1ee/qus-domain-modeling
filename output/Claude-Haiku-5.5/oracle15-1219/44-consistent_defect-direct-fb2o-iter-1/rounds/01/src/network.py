"""Subway network model: station/line/connection management and graph building.

The network keeps the raw dataset (stations and connections) as the single
source of truth. Every modification rebuilds the graph so that it stays
consistent with the data.
"""

import copy

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


def _validate_distance(value):
    """Return ``value`` as a positive integer number of meters."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Distance must be an integer number of meters, got {value!r}")
    if value <= 0:
        raise ValueError(f"Distance must be positive, got {value}")
    return value


class SubwayNetwork:
    """Subway network built from the dataset.

    Attributes:
        station_to_number: dict station name -> station number.
        graph: The weighted directed Graph (node = station number).
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError("Network data must be a dictionary")
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise ValueError("Network data must contain 'stations' and 'connections' lists")

        self._stations = []
        self._connections = []
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = None

        seen = set()
        for entry in stations:
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                raise ValueError("Each station must be an object with a string 'name'")
            name = entry["name"].strip()
            if not name:
                raise ValueError("Station names cannot be empty")
            if name in seen:
                raise ValueError(f"Duplicate station name '{name}'")
            seen.add(name)
            lines = [str(line).strip() for line in entry.get("lines", [])]
            self._stations.append({"name": name, "lines": lines})

        for entry in connections:
            if not isinstance(entry, dict):
                raise ValueError("Each connection must be an object")
            self._connections.append(
                {
                    "source": str(entry.get("source", "")).strip(),
                    "dest": str(entry.get("dest", "")).strip(),
                    "distance": _validate_distance(entry.get("distance")),
                    "line": str(entry.get("line", "")).strip(),
                }
            )

        self._rebuild()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from the JSON dataset file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------
    def _rebuild(self):
        """Rebuild station numbering, the graph and lookup tables."""
        self.station_to_number = {}
        self.number_to_station = {}
        graph = Graph()

        for number, station in enumerate(self._stations):
            name = station["name"]
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            graph.add_node(number)
            graph.set_station_lines(name, station["lines"])

        for conn in self._connections:
            if conn["source"] not in self.station_to_number:
                raise ValueError(f"Connection references unknown station '{conn['source']}'")
            if conn["dest"] not in self.station_to_number:
                raise ValueError(f"Connection references unknown station '{conn['dest']}'")
            graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )
        self.graph = graph

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all station names in numbering order."""
        return [station["name"] for station in self._stations]

    def number_of(self, name):
        """Return the station number for ``name``."""
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for ``number``."""
        if number not in self.number_to_station:
            raise KeyError(f"Unknown station number {number}")
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the list of lines serving the station ``name``."""
        return list(self._find_station(name)["lines"])

    def all_line_names(self):
        """Return the sorted set of all line names used in stations or connections."""
        names = set()
        for station in self._stations:
            names.update(station["lines"])
        for conn in self._connections:
            names.add(conn["line"])
        return sorted(names)

    def line_stations(self, line):
        """Return the station names served by ``line`` in dataset order."""
        return [s["name"] for s in self._stations if line in s["lines"]]

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [s["name"] for s in self._stations if len(s["lines"]) > 1]

    def raw_data(self):
        """Return a copy of the raw dataset (stations and connections)."""
        return {
            "stations": [
                {"name": s["name"], "lines": list(s["lines"])} for s in self._stations
            ],
            "connections": copy.deepcopy(self._connections),
        }

    def _find_station(self, name):
        for station in self._stations:
            if station["name"] == name:
                return station
        raise KeyError(f"Unknown station '{name}'")

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances_m):
        """Add a new line with the given ordered stations.

        Unknown stations are created. Connections are added in both directions.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line.
            distances_m: Distances (meters) between consecutive stations.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("Line name cannot be empty")
        if line in self.all_line_names():
            raise ValueError(f"Line '{line}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot contain the same station twice")
        if len(distances_m) != len(names) - 1:
            raise ValueError("Exactly one distance is required between consecutive stations")
        distances = [_validate_distance(d) for d in distances_m]

        for name in names:
            try:
                station = self._find_station(name)
            except KeyError:
                station = {"name": name, "lines": []}
                self._stations.append(station)
            if line not in station["lines"]:
                station["lines"].append(line)

        for index, distance in enumerate(distances):
            self._connections.append(
                {"source": names[index], "dest": names[index + 1], "distance": distance, "line": line}
            )
            self._connections.append(
                {"source": names[index + 1], "dest": names[index], "distance": distance, "line": line}
            )
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines."""
        station = self._find_station(old_name)
        if new_name is not None:
            new_name = str(new_name).strip()
            if not new_name:
                raise ValueError("New station name cannot be empty")
            if new_name != old_name:
                if any(s["name"] == new_name for s in self._stations):
                    raise ValueError(f"Station '{new_name}' already exists")
                station["name"] = new_name
                for conn in self._connections:
                    if conn["source"] == old_name:
                        conn["source"] = new_name
                    if conn["dest"] == old_name:
                        conn["dest"] = new_name
        if lines is not None:
            station["lines"] = [str(line).strip() for line in lines]
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations (both directions)."""
        distance = _validate_distance(distance)
        matched = 0
        for conn in self._connections:
            pair = (conn["source"], conn["dest"])
            if pair in ((source, dest), (dest, source)) and (line is None or conn["line"] == line):
                conn["distance"] = distance
                matched += 1
        if matched == 0:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        self._rebuild()
        return matched
