"""Subway network model built from the dataset.

SubwayNetwork converts the station/connection records of subway_data.json into
a weighted Graph, assigns integer station numbers, and offers station-name
lookup and standardization.
"""

import re

from data_loader import DATA_FILE_PATH
from models import Edge, Graph


def _compact(text):
    """Normalize a station name for loose matching (ignores spaces, hyphens, apostrophes, case)."""
    return re.sub(r"[\s\-'\u2019_]", "", text).casefold()


class SubwayNetwork:
    """Beijing Subway network: stations, lines, and the weighted graph.

    Attributes:
        name: human-readable network name.
        data_file: path of the dataset the network was built from.
        version: dataset version string.
        station_lines: dict station name -> list of line names.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        line_stations: dict line name -> list of station names on the line.
        graph: the weighted Graph of the network.
        build_warnings: list of messages about skipped or invalid records.
    """

    def __init__(self, data, name="Beijing Subway", data_file=DATA_FILE_PATH, version=None):
        if not isinstance(data, dict):
            raise ValueError("Subway network data must be a dictionary")
        self.name = name
        self.data_file = data_file
        self.version = str(version if version is not None else data.get("version", "1.0"))
        self.data = data
        self.station_lines = {}
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self.graph = Graph()
        self.build_warnings = []
        self._index = {}
        self._build()

    # ------------------------------------------------------------------ build
    def _build(self):
        """Populate stations, lines, lookup index, and graph from the raw data."""
        for entry in self.data.get("stations", []):
            if not isinstance(entry, dict):
                self.build_warnings.append("Skipped a station record that is not an object")
                continue
            name = re.sub(r"\s+", " ", str(entry.get("name", ""))).strip()
            if not name:
                self.build_warnings.append("Skipped a station record without a name")
                continue
            lines = [str(line).strip() for line in entry.get("lines", []) if str(line).strip()]
            if name in self.station_lines:
                for line in lines:
                    if line not in self.station_lines[name]:
                        self.station_lines[name].append(line)
            else:
                number = len(self.station_to_number)
                self.station_to_number[name] = number
                self.number_to_station[number] = name
                self.station_lines[name] = lines

        for name, number in self.station_to_number.items():
            self.graph.add_node(number)
            self.graph.set_station_lines(name, self.station_lines[name])
            for line in self.station_lines[name]:
                self.line_stations.setdefault(line, []).append(name)

        for name in self.station_to_number:
            self._index.setdefault(name.casefold(), name)
            self._index.setdefault(_compact(name), name)

        for conn in self.data.get("connections", []):
            if not isinstance(conn, dict):
                self.build_warnings.append("Skipped a connection record that is not an object")
                continue
            src = str(conn.get("source", "")).strip()
            dst = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            if src not in self.station_to_number or dst not in self.station_to_number:
                self.build_warnings.append(f"Skipped connection {src} - {dst}: unknown station")
                continue
            try:
                distance = float(conn.get("distance"))
                edge = Edge(self.station_to_number[src], self.station_to_number[dst], distance, line)
                self.graph.add_edge(edge)
            except (TypeError, ValueError) as exc:
                self.build_warnings.append(f"Skipped connection {src} - {dst}: {exc}")

    # ---------------------------------------------------------------- queries
    def has_station(self, name):
        """Return True if the exact official station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name of a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all official station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all line names in dataset order."""
        return list(self.line_stations)

    def stations_on_line(self, line):
        """Return the station names served by a line."""
        return list(self.line_stations.get(line, []))

    def lines_of(self, name):
        """Return the line names served by a station."""
        return list(self.station_lines.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station serves more than one line."""
        return len(self.station_lines.get(name, [])) > 1

    def resolve_station_name(self, raw):
        """Standardize a user-entered station name to the official name.

        Accepts case-insensitive names, names with differing spacing or
        punctuation, and names with a trailing Chinese '站' suffix.
        Returns None if no station matches.
        """
        if raw is None:
            return None
        text = re.sub(r"\s+", " ", str(raw)).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        candidates = [text]
        if text.endswith("站"):
            candidates.append(text[:-1].strip())
        for candidate in candidates:
            for key in (candidate.casefold(), _compact(candidate)):
                if key in self._index:
                    return self._index[key]
        return None
