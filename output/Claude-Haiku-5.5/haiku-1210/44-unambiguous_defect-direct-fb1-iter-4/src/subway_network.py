"""Construction of the subway graph from the raw dataset.

Assigns station numbers, builds the weighted undirected Graph, and provides
station/line name standardization helpers.
"""

import re

from models import Edge, Graph


def normalize_name(name):
    """Normalize a station name for lenient matching.

    Lower-cases the text, removes whitespace and common separators, and strips a
    trailing "站" (station) suffix. Example: "Xizhimen 站" -> "xizhimen".
    """
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-_\u00b7\u2022]+", "", text)
    if text.endswith("\u7ad9"):
        text = text[:-1]
    return text


def normalize_line(name):
    """Normalize a line name: lower-case and collapse internal whitespace."""
    return " ".join(str(name).lower().split())


class SubwayNetwork:
    """The subway network: a Graph plus station-number mappings.

    Attributes:
        graph: the weighted undirected Graph (nodes are station numbers).
        station_to_number: dict mapping official station name -> station number.
        number_to_station: dict mapping station number -> official station name.
        warnings: list of messages produced while building the network.
    """

    def __init__(self, data):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.warnings = []
        self._normalized = {}
        self._lines = set()
        self._build(data)

    # ----- construction ----------------------------------------------------
    def _add_station(self, name, lines=()):
        """Register a station (if new) and merge in the given line names."""
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_node(number)
            self.graph.set_station_lines(name, [])
            key = normalize_name(name)
            if key:
                self._normalized.setdefault(key, name)
        merged = list(self.graph.station_lines.get(name, []))
        for line in lines:
            if line and line not in merged:
                merged.append(line)
        self.graph.set_station_lines(name, merged)
        self._lines.update(merged)
        return self.station_to_number[name]

    def _build(self, data):
        """Populate the graph from the dataset dictionary."""
        for entry in data.get("stations", []):
            name = str(entry.get("name", "")).strip()
            if not name:
                self.warnings.append("skipped a station entry without a name")
                continue
            lines = [str(line).strip() for line in entry.get("lines", []) if str(line).strip()]
            self._add_station(name, lines)

        for index, conn in enumerate(data.get("connections", [])):
            src = str(conn.get("source", "")).strip()
            dst = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            try:
                distance = int(conn.get("distance"))
            except (TypeError, ValueError):
                self.warnings.append(f"connection #{index} has an invalid distance; skipped")
                continue
            if not src or not dst:
                self.warnings.append(f"connection #{index} has a missing endpoint; skipped")
                continue
            if src == dst:
                self.warnings.append(f"connection #{index} is a self-loop ('{src}'); skipped")
                continue
            if distance < 0:
                self.warnings.append(f"connection #{index} has a negative distance; skipped")
                continue
            for endpoint in (src, dst):
                if endpoint not in self.station_to_number:
                    self.warnings.append(
                        f"station '{endpoint}' used by a connection is not declared; added automatically"
                    )
            src_num = self._add_station(src, [line] if line else [])
            dst_num = self._add_station(dst, [line] if line else [])
            self.graph.add_edge(Edge(src_num, dst_num, distance, line))

    # ----- lookups ---------------------------------------------------------
    def has_station(self, name):
        """Return True if the official station name exists."""
        return name in self.station_to_number

    def number_of(self, name):
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name of a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all official station names, sorted alphabetically."""
        return sorted(self.station_to_number.keys())

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def line_names(self):
        """Return all known line names, sorted."""
        return sorted(self._lines)

    def resolve_station(self, raw):
        """Standardize user input to an official station name.

        Returns:
            The official station name, or None if no station matches.
        """
        text = str(raw).strip()
        if text in self.station_to_number:
            return text
        key = normalize_name(text)
        if not key:
            return None
        return self._normalized.get(key)

    def resolve_line(self, raw):
        """Standardize user input to an official line name.

        Accepts a bare number such as "1" meaning "Line 1".

        Returns:
            The official line name, or None if no line matches.
        """
        text = str(raw).strip()
        if not text:
            return None
        if text.isdigit():
            text = f"Line {text}"
        key = normalize_line(text)
        for line in self.line_names():
            if normalize_line(line) == key:
                return line
        return None
