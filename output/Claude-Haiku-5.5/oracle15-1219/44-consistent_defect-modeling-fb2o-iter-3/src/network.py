"""
Construction of the subway network model from the raw dataset.

The ``Network`` object owns the weighted graph, the station-name to
station-number mapping (numbers are assigned here, not by the graph), and
helpers for resolving user-entered station names.

Each listed connection is usable in both directions: physically a segment of
track can be travelled either way, so the graph is treated as weighted
undirected (each connection is stored as two directed edges).
"""

import difflib
import re

from models import Edge, Graph

# Cutoff for fuzzy station-name matching (0..1, higher is stricter).
FUZZY_MATCH_CUTOFF = 0.6


def normalize_station_name(name) -> str:
    """
    Normalise a station name for comparison.

    Removes whitespace, ignores case and drops a trailing station suffix
    ("站" or "station").
    """
    text = re.sub(r"\s+", "", str(name)).casefold()
    for suffix in ("站", "station"):
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
            break
    return text


class Network:
    """
    The subway network: graph plus name/number bookkeeping.

    Attributes:
        graph: The weighted ``Graph``.
        station_to_number: Mapping station name -> station number.
        number_to_name: Mapping station number -> station name.
        line_stations: Mapping line name -> ordered list of station names.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self.line_stations = {}
        self._normalized = {}

    def number_for(self, name: str) -> int:
        """Return the number of a station, registering it if it is new."""
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self._normalized.setdefault(normalize_station_name(name), name)
            self.graph.add_node(number)
        return self.station_to_number[name]

    def station_names(self) -> list:
        """Return all station names in numbering order."""
        return [self.number_to_name[n] for n in sorted(self.number_to_name)]

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is served by two or more lines."""
        return len(self.graph.lines_of_station(name)) >= 2

    def resolve_name(self, user_input):
        """
        Standardise a user-entered station name.

        Returns:
            (official name or None, message or None). ``None`` as the name means
            no station could be matched. A message describes any correction made.
        """
        text = "" if user_input is None else str(user_input).strip()
        if not text:
            return None, None
        if text in self.station_to_number:
            return text, None

        key = normalize_station_name(text)
        if key in self._normalized:
            name = self._normalized[key]
            message = f"'{text}' standardized to '{name}'"
            return name, message

        matches = difflib.get_close_matches(key, list(self._normalized), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            name = self._normalized[matches[0]]
            return name, f"'{text}' matched to nearest station '{name}'"
        return None, None

    def _add_line_station(self, line, name) -> None:
        names = self.line_stations.setdefault(line, [])
        if name not in names:
            names.append(name)


def build_network(data: dict) -> Network:
    """
    Build a ``Network`` from the raw dataset dictionary.

    Every listed connection is added in both directions (weighted undirected
    graph). A reverse edge is not duplicated if the reverse connection on the
    same line is also listed.

    Args:
        data: Dictionary with ``stations`` and ``connections`` lists.

    Returns:
        A populated ``Network``.
    """
    network = Network()

    for station in data.get("stations", []):
        name = str(station["name"]).strip()
        lines = [str(line) for line in station.get("lines", [])]
        network.number_for(name)
        network.graph.set_station_lines(name, lines)
        for line in lines:
            network._add_line_station(line, name)

    added_keys = set()

    def add_connection(source, dest, distance, line):
        key = (source, dest, line)
        if key in added_keys:
            return
        added_keys.add(key)
        network.graph.add_edge(Edge(source, dest, distance, line))

    for connection in data.get("connections", []):
        source_name = str(connection["source"]).strip()
        dest_name = str(connection["dest"]).strip()
        line = str(connection["line"])
        distance = int(connection["distance"])
        source = network.number_for(source_name)
        dest = network.number_for(dest_name)

        add_connection(source, dest, distance, line)
        add_connection(dest, source, distance, line)

        network._add_line_station(line, source_name)
        network._add_line_station(line, dest_name)

    return network
