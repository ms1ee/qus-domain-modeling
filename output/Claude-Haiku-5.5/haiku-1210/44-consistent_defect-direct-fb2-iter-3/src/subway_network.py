"""Builds the weighted directed subway graph from the dataset and resolves station names."""

import difflib
import re

from models import Edge, Graph

# Similarity cutoff used when matching an unknown station name to the nearest station.
FUZZY_MATCH_CUTOFF = 0.6


class StationResolutionError(Exception):
    """Raised when a station name cannot be matched to any station."""


def normalize_name(name: str) -> str:
    """Normalize a station name for lookup: lower case, no spaces/hyphens/underscores,
    and without a trailing '站' or 'station' suffix."""
    key = re.sub(r"[\s_\-]+", "", name).lower()
    for suffix in ("station", "站"):
        if key.endswith(suffix) and len(key) > len(suffix):
            key = key[: -len(suffix)]
            break
    return key


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Station names are mapped to integer numbers (``station_to_number``) and the
    connections are stored as directed Edge objects inside ``graph``.
    """

    def __init__(self, data: dict):
        self.data = data
        self.station_to_number = {}   # station name -> number
        self.number_to_station = {}   # number -> station name
        self.graph = Graph()
        self._normalized = {}         # normalized key -> official name
        self._build()

    # ----- construction ------------------------------------------------------
    def _number_for(self, name):
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_node(number)
        return self.station_to_number[name]

    def _build(self):
        station_lines = {}
        for st in self.data.get("stations", []):
            name = st["name"]
            self._number_for(name)
            lines = station_lines.setdefault(name, [])
            for line in st.get("lines", []):
                if line not in lines:
                    lines.append(line)

        for conn in self.data.get("connections", []):
            for key in ("source", "dest"):
                name = conn[key]
                self._number_for(name)
                station_lines.setdefault(name, [])

        for name, lines in station_lines.items():
            self.graph.set_station_lines(name, lines)
            self._normalized.setdefault(normalize_name(name), name)

        all_lines = set()
        for lines in station_lines.values():
            all_lines.update(lines)

        for conn in self.data.get("connections", []):
            distance = int(round(float(conn["distance"])))
            line = conn["line"]
            all_lines.add(line)
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    distance,
                    line,
                )
            )
        self.line_names = sorted(all_lines)

    # ----- queries -----------------------------------------------------------
    @property
    def station_names(self) -> list:
        return sorted(self.station_to_number)

    def number_of(self, name) -> int:
        return self.station_to_number[name]

    def station_name(self, number) -> str:
        return self.number_to_station[number]

    def lines_of(self, name) -> list:
        return list(self.graph.station_lines.get(name, []))

    def transfer_stations(self) -> list:
        """Names of stations served by more than one line."""
        return sorted(n for n, lines in self.graph.station_lines.items() if len(lines) > 1)

    def resolve_station(self, raw_name: str):
        """Map user input to an official station name.

        Returns:
            (official_name, exact_match) - exact_match is False when the name was
            matched to the nearest known station instead of an exact match.

        Raises:
            StationResolutionError: if no station is similar enough.
        """
        if raw_name is None or not raw_name.strip():
            raise StationResolutionError("Station name cannot be empty")
        name = raw_name.strip()
        if name in self.station_to_number:
            return name, True
        key = normalize_name(name)
        if key in self._normalized:
            return self._normalized[key], True
        matches = difflib.get_close_matches(key, list(self._normalized), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            return self._normalized[matches[0]], False
        raise StationResolutionError(f"Station '{name}' does not exist")
