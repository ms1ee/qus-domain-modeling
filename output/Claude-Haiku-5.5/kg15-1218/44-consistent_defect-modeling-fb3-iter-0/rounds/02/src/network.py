"""Subway network model: station numbering, graph construction and data maintenance."""

import copy
import difflib

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


def _station_key(name):
    """Normalise a station name for lenient matching (spaces, '站' suffix and case ignored)."""
    text = "".join(str(name).split()).replace("站", "")
    return text.lower()


class SubwayNetwork:
    """Holds the subway dataset, the station numbering and the weighted graph.

    A connection listed only in one direction is also made usable in the reverse
    direction (subway lines are travelled both ways), unless the reverse pair is
    listed explicitly.

    Attributes:
        data: deep copy of the dataset ('stations' and 'connections' lists).
        station_to_number: mapping official station name -> station number.
        number_to_station: mapping station number -> official station name.
        graph: the Graph instance built from the dataset.
        lines: sorted list of all line names in the network.
    """

    def __init__(self, data):
        self.data = {
            "stations": copy.deepcopy(data.get("stations", [])),
            "connections": copy.deepcopy(data.get("connections", [])),
        }
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self.lines = []
        self._key_index = {}
        self.rebuild()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network from the JSON data file."""
        return cls(load_subway_data(path))

    def _assign(self, name):
        """Return the number of a station, assigning a new one if necessary."""
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
        return self.station_to_number[name]

    def rebuild(self):
        """Rebuild station numbering, station-line index and graph from the dataset."""
        self.station_to_number = {}
        self.number_to_station = {}
        station_lines = {}

        for station in self.data["stations"]:
            name = station["name"]
            self._assign(name)
            lines = station_lines.setdefault(name, [])
            for line in station.get("lines", []):
                if line not in lines:
                    lines.append(line)

        for conn in self.data["connections"]:
            self._assign(conn["source"])
            self._assign(conn["dest"])
            for name in (conn["source"], conn["dest"]):
                lines = station_lines.setdefault(name, [])
                if conn["line"] not in lines:
                    lines.append(conn["line"])

        listed_pairs = {(conn["source"], conn["dest"]) for conn in self.data["connections"]}

        graph = Graph()
        for number in self.number_to_station:
            graph.add_node(number)
        for name, lines in station_lines.items():
            graph.set_station_lines(name, lines)
        for conn in self.data["connections"]:
            source_number = self.station_to_number[conn["source"]]
            dest_number = self.station_to_number[conn["dest"]]
            graph.add_edge(Edge(source_number, dest_number, conn["distance"], conn["line"]))
            if (conn["dest"], conn["source"]) not in listed_pairs:
                # Reverse direction is usable as well when it is not listed explicitly.
                graph.add_edge(Edge(dest_number, source_number, conn["distance"], conn["line"]))
        self.graph = graph

        self._key_index = {}
        for name in self.station_to_number:
            self._key_index.setdefault(_station_key(name), name)

        line_set = {conn["line"] for conn in self.data["connections"]}
        for lines in station_lines.values():
            line_set.update(lines)
        self.lines = sorted(line_set)

    def resolve_station(self, query):
        """Standardise a user-supplied station name.

        Returns:
            (official station name, exact_match flag). When no exact match exists,
            the nearest station name is returned with exact_match False.

        Raises:
            ValueError: if the query is empty.
            LookupError: if the network contains no stations.
        """
        text = str(query).strip() if query is not None else ""
        if not text:
            raise ValueError("Station name must not be empty")
        if text in self.station_to_number:
            return text, True
        key = _station_key(text)
        if key in self._key_index:
            return self._key_index[key], True
        if not self._key_index:
            raise LookupError("The subway network contains no stations")
        candidates = difflib.get_close_matches(
            key, list(self._key_index.keys()), n=1, cutoff=0.0
        )
        return self._key_index[candidates[0]], False

    def find_station_entry(self, name):
        """Return the station dictionary with the exact official name, or None."""
        for station in self.data["stations"]:
            if station["name"] == name:
                return station
        return None

    def _add_connection(self, source, dest, distance, line):
        self.data["connections"].append(
            {"source": source, "dest": dest, "distance": int(distance), "line": line}
        )

    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line with its ordered station sequence and inter-station distances.

        Args:
            line_name: name of the new line.
            station_names: ordered list of station names on the line.
            distances: list of distances in meters between consecutive stations.
            bidirectional: whether to add connections in both directions.

        Raises:
            ValueError: if the input is inconsistent or the line already exists.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.lines:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        distances = [int(d) for d in distances]
        if any(d <= 0 for d in distances):
            raise ValueError("Distances must be positive")

        existing = {station["name"]: station for station in self.data["stations"]}
        for name in names:
            if name in existing:
                station = existing[name]
                station.setdefault("lines", [])
                if line_name not in station["lines"]:
                    station["lines"].append(line_name)
            else:
                station = {"name": name, "lines": [line_name]}
                self.data["stations"].append(station)
                existing[name] = station

        for index, distance in enumerate(distances):
            self._add_connection(names[index], names[index + 1], distance, line_name)
            if bidirectional:
                self._add_connection(names[index + 1], names[index], distance, line_name)

        self.rebuild()

    def update_station(self, name, lines=None, new_name=None):
        """Modify a station's line list and/or rename it.

        Raises:
            ValueError: if the station does not exist or the new name is taken.
        """
        entry = self.find_station_entry(name)
        if entry is None:
            raise ValueError(f"Station '{name}' does not exist")
        if lines is not None:
            entry["lines"] = list(lines)
        if new_name and new_name != name:
            if self.find_station_entry(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        self.rebuild()

    def update_distance(self, source, dest, distance, both_directions=True):
        """Update the distance of the connection between two adjacent stations.

        Returns:
            int: number of connection records updated.

        Raises:
            ValueError: if the distance is not positive or no such connection exists.
        """
        if distance <= 0:
            raise ValueError("Distance must be positive")
        changed = 0
        for conn in self.data["connections"]:
            forward = conn["source"] == source and conn["dest"] == dest
            backward = both_directions and conn["source"] == dest and conn["dest"] == source
            if forward or backward:
                conn["distance"] = int(distance)
                changed += 1
        if changed == 0:
            raise ValueError(f"No connection between '{source}' and '{dest}'")
        self.rebuild()
        return changed
