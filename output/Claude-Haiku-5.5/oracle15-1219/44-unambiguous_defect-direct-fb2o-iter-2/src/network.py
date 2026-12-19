"""Subway network model built from the dataset.

Maps official station names to integer station numbers, builds the weighted
undirected ``Graph`` and offers lookup helpers used by the CLI and planner.
"""

from models import Edge, Graph


def _normalize(text):
    """Return a comparison key for names: no whitespace, case-insensitive."""
    return "".join(str(text).split()).casefold()


class SubwayNetwork:
    """In-memory representation of the Beijing Subway network.

    Attributes:
        station_to_number: dict official station name -> station number.
        number_to_station: list indexed by station number -> station name.
        graph: the weighted undirected ``Graph`` (vertices are station numbers).
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise TypeError("Subway data must be a dict")
        self._data = data
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self._line_order = []        # lines in order of first appearance
        self._line_stations = {}     # line -> ordered list of station names
        self._station_index = {}     # normalized name -> official name
        self._line_index = {}        # normalized line -> official line
        self._build()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self):
        for st in self._data.get("stations", []):
            name = str(st["name"]).strip()
            self._register_station(name)
            for line in st.get("lines", []):
                self._link_station_line(name, str(line).strip())

        for conn in self._data.get("connections", []):
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            distance = int(conn["distance"])

            self._register_station(src)
            self._register_station(dst)
            self._link_station_line(src, line)
            self._link_station_line(dst, line)
            self._add_line_station(line, src)
            self._add_line_station(line, dst)

            self.graph.add_edge(
                Edge(self.station_to_number[src], self.station_to_number[dst], distance, line)
            )

    def _register_station(self, name):
        if name in self.station_to_number:
            return
        number = len(self.number_to_station)
        self.station_to_number[name] = number
        self.number_to_station.append(name)
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, [])
        self._station_index.setdefault(self._normalize_station(name), name)

    def _link_station_line(self, name, line):
        if not line:
            return
        lines = self.graph.station_lines[name]
        if line not in lines:
            lines.append(line)
        if line not in self._line_order:
            self._line_order.append(line)
            self._line_index[_normalize(line)] = line
        self._add_line_station(line, name)

    def _add_line_station(self, line, name):
        stations = self._line_stations.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    @staticmethod
    def _normalize_station(name):
        key = _normalize(name)
        if key.endswith("站"):
            key = key[:-1]
        return key

    # ------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------
    def station_exists(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def standardize_station(self, raw_name):
        """Map a user-supplied name to the official station name, or None."""
        text = str(raw_name).strip()
        if text in self.station_to_number:
            return text
        return self._station_index.get(self._normalize_station(text))

    def standardize_line(self, raw_name):
        """Map a user-supplied line name to the official line name, or None."""
        text = str(raw_name).strip()
        if text in self._line_stations:
            return text
        return self._line_index.get(_normalize(text))

    def number_of(self, name):
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return a copy of the list of lines serving a station."""
        return self.graph.get_station_lines(name)

    def is_transfer_station(self, name):
        """Return True if more than one line serves the station."""
        return len(self.lines_of(name)) > 1

    def transfer_stations(self):
        """Return the list of interchange stations."""
        return [n for n in self.number_to_station if self.is_transfer_station(n)]

    def all_stations(self):
        """Return all official station names in registration order."""
        return list(self.number_to_station)

    def all_lines(self):
        """Return all line names in order of first appearance."""
        return list(self._line_order)

    def stations_on_line(self, line):
        """Return the stations served by ``line`` (empty list if unknown)."""
        return list(self._line_stations.get(line, []))

    @property
    def data(self):
        """The raw dataset dictionary this network was built from."""
        return self._data
