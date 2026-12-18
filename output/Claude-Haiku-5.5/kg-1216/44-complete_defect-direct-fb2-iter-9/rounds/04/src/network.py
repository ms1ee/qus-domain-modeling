"""Subway network construction and station/line lookup.

``SubwayNetwork`` turns the raw dataset dictionary into a ``Graph`` whose
vertices are station numbers assigned here, and provides name standardization
and transfer-station queries.
"""

import re

from models import Edge, Graph


class NetworkError(Exception):
    """Raised when the network cannot be built from the dataset."""


class SubwayNetwork:
    """Weighted graph model of the Beijing Subway network.

    Attributes:
        station_to_number: Mapping of official station name to station number.
        number_to_name: Mapping of station number to station name.
        graph: The ``Graph`` instance containing stations and connections.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise NetworkError("subway data must be a dictionary")
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self._lines = set()
        self._build(data)

    # ------------------------------------------------------------------ build
    def _register(self, name):
        """Assign a number to a station name if it is new and return the number."""
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
        return self.station_to_number[name]

    def _build(self, data):
        stations = data.get("stations") or []
        connections = data.get("connections") or []

        for station in stations:
            if not isinstance(station, dict):
                continue
            name = str(station.get("name", "")).strip()
            if not name:
                continue
            self._register(name)
            lines = [str(line).strip() for line in station.get("lines", []) if str(line).strip()]
            self.graph.set_station_lines(name, lines)
            self._lines.update(lines)

        seen = set()
        for conn in connections:
            if not isinstance(conn, dict):
                continue
            src = str(conn.get("source", "")).strip()
            dst = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            if not src or not dst or src == dst:
                continue
            try:
                distance = int(round(float(conn.get("distance", 0))))
            except (TypeError, ValueError):
                continue
            if distance < 0:
                continue
            # The dataset may list a connection in both directions; keep one.
            key = (frozenset((src, dst)), line)
            if key in seen:
                continue
            seen.add(key)
            src_num = self._register(src)
            dst_num = self._register(dst)
            if line:
                self._lines.add(line)
            self.graph.add_edge(Edge(src_num, dst_num, distance, line))

    # ----------------------------------------------------------- name lookup
    def has_station(self, name):
        """Return True if ``name`` is an exact official station name."""
        return name in self.station_to_number

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number.keys())

    def standardize_station_name(self, raw):
        """Map user input to an official station name.

        Surrounding and repeated whitespace is removed, and the optional
        suffix "站" is accepted with or without the character.

        Returns:
            str or None: The official name, or None if no station matches.
        """
        if raw is None:
            return None
        text = " ".join(str(raw).split())
        if not text:
            return None
        if text in self.station_to_number:
            return text
        if text.endswith("站") and text[:-1] in self.station_to_number:
            return text[:-1]
        if text + "站" in self.station_to_number:
            return text + "站"
        return None

    def number_of(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_name[number]

    def station_lines_of(self, name):
        """Return the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    # ------------------------------------------------------------ line lookup
    def lines(self):
        """Return all known line names sorted alphabetically."""
        return sorted(self._lines)

    def canonical_line(self, raw):
        """Resolve user input (e.g. "Line 1", "1号线") to a dataset line name.

        Returns:
            str or None: The matching line name, or None if unknown.
        """
        if raw is None:
            return None
        text = " ".join(str(raw).split())
        if not text:
            return None
        if text in self._lines:
            return text
        lowered = {line.lower(): line for line in self._lines}
        if text.lower() in lowered:
            return lowered[text.lower()]
        match = re.fullmatch(r"line\s*(\d+)", text, flags=re.IGNORECASE)
        if match:
            candidate = f"{match.group(1)}号线"
            if candidate in self._lines:
                return candidate
        return None

    # -------------------------------------------------------------- transfers
    def transfer_stations(self):
        """Return sorted names of stations where two or more lines meet."""
        result = []
        for number, name in self.number_to_name.items():
            lines = {edge.line for edge in self.graph.adjacent(number)}
            if len(lines) > 1:
                result.append(name)
        return sorted(result)
