"""Builds the subway network graph from the data file and resolves station names."""

import difflib
import re
import unicodedata

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

FUZZY_CUTOFF = 0.5


class UnknownStationError(Exception):
    """Raised when a station name cannot be matched to any station."""


def normalize_name(name):
    """Normalize a station name for comparison.

    Applies Unicode NFKC, lowercases, removes whitespace and separators,
    and strips a trailing '站' (station suffix).
    """
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    text = re.sub(r"[\s\-_·]+", "", text)
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """The subway network: station numbering, graph and name resolution.

    Attributes:
        data: the raw data dict the network was built from.
        station_to_number: dict station name -> station number.
        number_to_name: list station number -> station name.
        graph: the Graph instance holding edges keyed by station number.
    """

    def __init__(self, data):
        self.data = data
        self.station_to_number = {}
        self.number_to_name = []
        self.graph = Graph()
        self._normalized = {}

        for station in data.get("stations", []):
            name = station["name"]
            self._register(name)
            self.graph.set_station_lines(name, station.get("lines", []))

        for conn in data.get("connections", []):
            src = self._register(conn["source"])
            dst = self._register(conn["dest"])
            self.graph.add_edge(Edge(src, dst, int(conn["distance"]), conn["line"]))

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Build a network from the subway data file."""
        return cls(load_subway_data(path))

    def _register(self, name):
        """Assign a number to a station name if it has none yet."""
        if name not in self.station_to_number:
            number = len(self.number_to_name)
            self.number_to_name.append(name)
            self.station_to_number[name] = number
            self.graph.add_vertex(number)
            key = normalize_name(name)
            if key:
                self._normalized.setdefault(key, name)
        return self.station_to_number[name]

    def number(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def station_names(self):
        return list(self.number_to_name)

    def line_names(self):
        """Return the sorted list of all line names in the network."""
        lines = set()
        for conn in self.data.get("connections", []):
            lines.add(conn["line"])
        for station in self.data.get("stations", []):
            lines.update(station.get("lines", []))
        return sorted(lines)

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [name for name in self.number_to_name
                if len(self.graph.lines_of(name)) > 1]

    def resolve(self, name):
        """Resolve a user-entered station name.

        Returns (official_name, exact_match). exact_match is False when the
        name was matched to the nearest official station by fuzzy matching.
        Raises UnknownStationError if nothing matches.
        """
        if not isinstance(name, str) or not name.strip():
            raise UnknownStationError(str(name))
        stripped = name.strip()
        if stripped in self.station_to_number:
            return stripped, True
        key = normalize_name(stripped)
        if key in self._normalized:
            return self._normalized[key], True
        matches = difflib.get_close_matches(key, list(self._normalized), n=1, cutoff=FUZZY_CUTOFF)
        if matches:
            return self._normalized[matches[0]], False
        raise UnknownStationError(stripped)
