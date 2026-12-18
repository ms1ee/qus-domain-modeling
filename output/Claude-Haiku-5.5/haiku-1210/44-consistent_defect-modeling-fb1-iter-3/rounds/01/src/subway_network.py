"""Construction and lookup of the Beijing Subway network graph.

Stations are identified by names in the dataset and by integer station numbers
in the graph. Each listed connection produces a directed edge in its listed
direction; the reverse direction is added too, because subway tracks are
physically bidirectional, unless the reverse was listed explicitly.
"""

import difflib
import re

from models import Edge, Graph

_SEPARATOR_PATTERN = re.compile(r"[\s\-_·'’]+")
_SUFFIX_PATTERN = re.compile(r"(站|station)$")
FUZZY_MATCH_CUTOFF = 0.6


def normalize_station_name(name):
    """Return a normalized key for station name matching."""
    text = str(name).strip().casefold()
    text = _SEPARATOR_PATTERN.sub("", text)
    text = _SUFFIX_PATTERN.sub("", text)
    return text


class SubwayNetwork:
    """Subway network: station numbering, line data, and weighted graph.

    Attributes:
        station_to_number: dict station name -> station number.
        number_to_name: dict station number -> station name.
        line_stations: dict line name -> ordered list of station names.
        graph: Graph instance holding the directed weighted edges.
    """

    def __init__(self, data):
        self.station_to_number = {}
        self.number_to_name = {}
        self.line_stations = {}
        self.graph = Graph()
        self._normalized_index = {}
        self._build(data)

    def _build(self, data):
        """Build numbering, line data, station-line map and edges from raw data."""
        stations = data.get("stations", [])
        connections = data.get("connections", [])

        names = []
        lines_of = {}

        def ensure_station(name):
            if name not in lines_of:
                lines_of[name] = []
                names.append(name)
            return lines_of[name]

        for station in stations:
            current = ensure_station(station["name"])
            for line in station.get("lines", []):
                if line not in current:
                    current.append(line)

        for conn in connections:
            for name in (conn["source"], conn["dest"]):
                ensure_station(name)
            line = conn["line"]
            for name in (conn["source"], conn["dest"]):
                if line not in lines_of[name]:
                    lines_of[name].append(line)
            ordered = self.line_stations.setdefault(line, [])
            for name in (conn["source"], conn["dest"]):
                if name not in ordered:
                    ordered.append(name)

        # Assign station numbers in dataset order.
        for number, name in enumerate(names):
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.set_station_lines(name, lines_of[name])
            self._normalized_index.setdefault(normalize_station_name(name), name)
            self.graph.add_node(number)

        listed = {(c["source"], c["dest"], c["line"]) for c in connections}
        for conn in connections:
            src = self.station_to_number[conn["source"]]
            dst = self.station_to_number[conn["dest"]]
            distance = int(conn["distance"])
            line = conn["line"]
            self.graph.add_edge(Edge(src, dst, distance, line))
            if (conn["dest"], conn["source"], line) not in listed:
                self.graph.add_edge(Edge(dst, src, distance, line))

    # ----- lookups -----------------------------------------------------------

    def number_of(self, name):
        """Return the station number for a station name.

        Raises:
            KeyError: if the station is unknown.
        """
        if name not in self.station_to_number:
            raise KeyError(name)
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def lines_of(self, name):
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def all_lines(self):
        """Return all line names sorted alphabetically."""
        return sorted(self.line_stations)

    def resolve_station(self, name):
        """Standardize a user-supplied station name.

        Matching order: exact name, normalized name, then the nearest name by
        similarity. Returns None when nothing is similar enough.

        Returns:
            str or None: the official station name.
        """
        text = (name or "").strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        key = normalize_station_name(text)
        if key in self._normalized_index:
            return self._normalized_index[key]
        close = difflib.get_close_matches(
            key, list(self._normalized_index), n=1, cutoff=FUZZY_MATCH_CUTOFF
        )
        if close:
            return self._normalized_index[close[0]]
        return None
