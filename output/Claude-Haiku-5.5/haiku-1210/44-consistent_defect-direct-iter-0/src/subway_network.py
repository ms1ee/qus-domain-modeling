"""Subway network model: station registry, name standardisation and graph building.

Station numbers are assigned here (by the caller of ``Graph``), in the order in
which stations are first encountered in the dataset.
"""

import difflib

from models import Edge, Graph


FUZZY_MATCH_CUTOFF = 0.6


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be resolved to any known station."""

    def __init__(self, query):
        super().__init__(f"Station '{query}' does not exist")
        self.query = query


def normalize_name(name):
    """Normalise a station name for comparison.

    Removes surrounding whitespace, spaces, dashes and underscores, lowercases
    ASCII letters and strips a trailing Chinese "站" suffix.
    """
    text = str(name).strip().lower()
    for ch in (" ", "\t", "-", "_", "\u3000"):
        text = text.replace(ch, "")
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """Holds the raw network data together with the derived weighted graph.

    Attributes:
        data: the raw dataset dict (``stations`` and ``connections``).
        graph: the ``Graph`` built from ``data``.
        station_to_number: mapping from official station name to station number.
        number_to_name: mapping from station number to official station name.
    """

    def __init__(self, data, bidirectional=True):
        self.data = data
        self.bidirectional = bidirectional
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self._normalized_index = {}
        self.rebuild()

    @classmethod
    def from_data(cls, data, bidirectional=True):
        """Create a network from a loaded dataset dict."""
        return cls(data, bidirectional)

    def rebuild(self):
        """(Re)build station numbering and the graph from ``self.data``.

        Connections are added in the direction in which they are listed. When
        ``bidirectional`` is True, the reverse direction is added for any
        connection whose reverse is not already listed, so that trains can run
        in both directions along every physical segment.
        """
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self._normalized_index = {}

        lines_by_station = {}
        order = []

        def add_lines(name, lines):
            if name not in lines_by_station:
                lines_by_station[name] = []
                order.append(name)
            for line in lines:
                if line not in lines_by_station[name]:
                    lines_by_station[name].append(line)

        for station in self.data["stations"]:
            add_lines(station["name"], station.get("lines", []))
        for conn in self.data["connections"]:
            add_lines(conn["source"], [conn["line"]])
            add_lines(conn["dest"], [conn["line"]])

        for name in order:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self._normalized_index.setdefault(normalize_name(name), name)
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, lines_by_station[name])

        listed = set()
        for conn in self.data["connections"]:
            listed.add((conn["source"], conn["dest"], conn["line"]))
            self.graph.add_edge(self._make_edge(conn["source"], conn["dest"],
                                                conn["distance"], conn["line"]))

        if self.bidirectional:
            for conn in self.data["connections"]:
                reverse_key = (conn["dest"], conn["source"], conn["line"])
                if reverse_key not in listed:
                    listed.add(reverse_key)
                    self.graph.add_edge(self._make_edge(conn["dest"], conn["source"],
                                                        conn["distance"], conn["line"]))

    def _make_edge(self, source_name, dest_name, distance, line):
        return Edge(self.station_to_number[source_name],
                    self.station_to_number[dest_name],
                    int(distance), line)

    def resolve_station(self, name):
        """Resolve user input to an official station name.

        Returns:
            (official_name, exact): ``exact`` is False when the input was only
            matched to the nearest station by fuzzy matching.

        Raises:
            StationNotFoundError: if no station is close enough to the input.
        """
        text = "" if name is None else str(name).strip()
        if not text:
            raise StationNotFoundError(name)
        if text in self.station_to_number:
            return text, True
        key = normalize_name(text)
        if key in self._normalized_index:
            return self._normalized_index[key], True
        matches = difflib.get_close_matches(
            key, list(self._normalized_index.keys()), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if matches:
            return self._normalized_index[matches[0]], False
        raise StationNotFoundError(text)

    def number_of(self, name):
        """Station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Official station name for a station number."""
        return self.number_to_name[number]

    def lines_of(self, name):
        """Lines serving the given official station name."""
        return list(self.graph.station_lines.get(name, []))

    def station_names(self):
        """Sorted list of all official station names."""
        return sorted(self.station_to_number.keys())

    def line_names(self):
        """Sorted list of all line names present in the network."""
        lines = set()
        for conn in self.data["connections"]:
            lines.add(conn["line"])
        for station in self.data["stations"]:
            lines.update(station.get("lines", []))
        return sorted(lines)
