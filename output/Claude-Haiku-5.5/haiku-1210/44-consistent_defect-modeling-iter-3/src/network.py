"""
Subway network construction and station name resolution.

``SubwayNetwork`` assigns station numbers, builds the ``Graph`` from raw
dataset records, and keeps lookup tables. Connections are expanded into
two directed edges (one per direction) so that the physical track can be
traversed both ways; duplicate directed edges are skipped.
"""

import difflib
import unicodedata

from models import Edge, Graph


class DataFormatError(Exception):
    """Raised when the raw dataset references unknown or malformed records."""


class StationNotFoundError(ValueError):
    """Raised when a station name cannot be matched to any known station."""


def _normalize(name):
    """Normalise a station name for lenient matching."""
    text = unicodedata.normalize("NFKC", name).strip().lower()
    text = "".join(text.split())
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """Container for the subway graph and its lookup tables.

    Attributes:
        graph: The ``Graph`` with adjacency lists keyed by station number.
        name_to_number: Official station name -> station number.
        number_to_name: Station number -> official station name.
        lines: Line name -> list of station names served by that line.
    """

    def __init__(self):
        self.graph = Graph()
        self.name_to_number = {}
        self.number_to_name = {}
        self.lines = {}
        self._edge_keys = set()

    @classmethod
    def from_data(cls, data):
        """Build a network from the dataset dictionary.

        Args:
            data: Dict with ``stations`` and ``connections`` lists.

        Returns:
            SubwayNetwork: The populated network.

        Raises:
            DataFormatError: If records are malformed or reference unknown stations.
        """
        network = cls()
        try:
            for station in data["stations"]:
                network.add_station(station["name"], station["lines"])
            for connection in data["connections"]:
                network.add_connection(
                    connection["source"],
                    connection["dest"],
                    connection["distance"],
                    connection["line"],
                )
        except KeyError as exc:
            raise DataFormatError(f"Missing field in dataset: {exc}") from exc
        return network

    def add_station(self, name, lines):
        """Register a station and assign it the next station number."""
        if not name or not isinstance(name, str):
            raise DataFormatError("Station name must be a non-empty string")
        if name in self.name_to_number:
            raise DataFormatError(f"Duplicate station name '{name}'")
        number = f"{len(self.number_to_name) + 1:03d}"
        self.name_to_number[name] = number
        self.number_to_name[number] = name
        self.graph.set_station_lines(name, lines)
        for line in lines:
            self.lines.setdefault(line, []).append(name)
        return number

    def add_connection(self, source_name, dest_name, distance, line):
        """Add a bidirectional track segment as two directed edges."""
        if source_name not in self.name_to_number:
            raise DataFormatError(f"Connection references unknown station '{source_name}'")
        if dest_name not in self.name_to_number:
            raise DataFormatError(f"Connection references unknown station '{dest_name}'")
        if distance <= 0:
            raise DataFormatError(f"Connection {source_name}-{dest_name} has invalid distance")

        source = self.name_to_number[source_name]
        dest = self.name_to_number[dest_name]
        for origin, target in ((source, dest), (dest, source)):
            key = (origin, target, line)
            if key in self._edge_keys:
                continue
            self._edge_keys.add(key)
            self.graph.add_edge(Edge(origin, target, distance, line))

    def number_of(self, name):
        """Return the station number of an official station name."""
        if name not in self.name_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist, please check the station name")
        return self.name_to_number[name]

    def name_of(self, number):
        """Return the official station name of a station number."""
        return self.number_to_name[number]

    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.name_to_number.keys())

    def station_count(self):
        """Return the number of stations."""
        return len(self.name_to_number)


class StationResolver:
    """Maps user-entered station names to official station names.

    Resolution order: exact match, normalised match (case, whitespace and the
    trailing "站" suffix ignored), then nearest match by string similarity.
    """

    FUZZY_CUTOFF = 0.6

    def __init__(self, network):
        self._names = set(network.station_names())
        self._index = {}
        for name in network.station_names():
            self._index[_normalize(name)] = name

    def resolve(self, raw, label="Station"):
        """Resolve a raw station name.

        Args:
            raw: The name entered by the user.
            label: Label used in error messages (e.g. "Starting station").

        Returns:
            tuple: ``(official_name, exact)`` where ``exact`` is False when the
            name was matched to the nearest station.

        Raises:
            StationNotFoundError: If no station is close enough.
        """
        if raw is None or not raw.strip():
            raise StationNotFoundError(f"{label} name is empty, please enter a station name")
        candidate = raw.strip()
        if candidate in self._names:
            return candidate, True

        key = _normalize(candidate)
        if key in self._index:
            return self._index[key], True

        matches = difflib.get_close_matches(key, list(self._index.keys()), n=1, cutoff=self.FUZZY_CUTOFF)
        if matches:
            return self._index[matches[0]], False

        raise StationNotFoundError(f"{label} '{raw}' does not exist, please check the station name")
