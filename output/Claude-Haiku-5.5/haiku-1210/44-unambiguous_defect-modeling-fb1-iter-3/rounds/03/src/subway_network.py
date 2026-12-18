"""Subway network construction from the raw dataset and station/line name lookup."""

import unicodedata
from typing import Dict, List, Optional, Set

from models import Edge, Graph


def normalize_name(name) -> str:
    """Return the canonical form of a station or line name used for matching.

    Full-width characters are folded (NFKC), letter case is ignored and all
    whitespace is removed, so "line 1" and "Line1" match each other.
    """
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    return "".join(text.split())


def _lookup_keys(name) -> Set[str]:
    """Return matching keys for a station name, including versions without the 站 suffix."""
    key = normalize_name(name)
    keys = {key}
    for suffix in ("站", "station"):
        if key.endswith(suffix) and len(key) > len(suffix):
            keys.add(key[: -len(suffix)])
    return keys


class SubwayNetwork:
    """The subway network: station numbering, line membership and the weighted graph.

    Station numbers are assigned here (0-based, in order of first appearance)
    and are used as node identifiers in :class:`models.Graph`.
    """

    def __init__(self, data: dict) -> None:
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.line_stations: Dict[str, List[str]] = {}
        self.graph = Graph()
        self.skipped_connections: List[str] = []
        self._name_index: Dict[str, List[str]] = {}
        self._build(data)

    # ------------------------------------------------------------ building
    def _build(self, data: dict) -> None:
        for entry in data.get("stations", []):
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name", "")).strip()
            if not name:
                continue
            self._register_station(name)
            for line in entry.get("lines", []) or []:
                line_name = str(line).strip()
                if line_name:
                    self._attach_line(name, line_name)

        for conn in data.get("connections", []):
            try:
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                line = str(conn["line"]).strip()
                distance = conn["distance"]
            except (KeyError, TypeError):
                self.skipped_connections.append(f"malformed connection: {conn!r}")
                continue
            if not src or not dst or not line:
                self.skipped_connections.append(f"incomplete connection: {conn!r}")
                continue
            a = self._register_station(src)
            b = self._register_station(dst)
            try:
                self.graph.add_edge(Edge(a, b, distance, line))
            except (TypeError, ValueError) as exc:
                self.skipped_connections.append(f"invalid connection {src} - {dst} ({line}): {exc}")
                continue
            self._attach_line(src, line)
            self._attach_line(dst, line)

    def _register_station(self, name: str) -> int:
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_node(number)
        self.graph.station_lines.setdefault(name, [])
        for key in _lookup_keys(name):
            self._name_index.setdefault(key, []).append(name)
        return number

    def _attach_line(self, station: str, line: str) -> None:
        lines = self.graph.station_lines.setdefault(station, [])
        if line not in lines:
            lines.append(line)
        stations = self.line_stations.setdefault(line, [])
        if station not in stations:
            stations.append(station)

    # ------------------------------------------------------------ queries
    def station_number(self, name: str) -> int:
        """Return the station number for an official station name.

        Raises:
            KeyError: if the station is not part of the network.
        """
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def has_station(self, name: str) -> bool:
        """Return True if the official station name exists in the network."""
        return name in self.station_to_number

    def lines_of(self, name: str) -> List[str]:
        """Return a copy of the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def station_names(self) -> List[str]:
        """Return all official station names in station-number order."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def line_names(self) -> List[str]:
        """Return all line names in order of first appearance."""
        return list(self.line_stations)

    def transfer_stations(self) -> List[str]:
        """Return the names of stations served by more than one line."""
        return [name for name in self.station_names() if len(self.lines_of(name)) > 1]

    def resolve_station(self, text: str) -> Optional[str]:
        """Map user input to an official station name.

        Matching ignores case, whitespace, full-width forms and the trailing
        "站" / "station" suffix. Returns None if no unique station matches.
        """
        text = str(text).strip()
        if text in self.station_to_number:
            return text
        matches: Set[str] = set()
        for key in _lookup_keys(text):
            matches.update(self._name_index.get(key, []))
        if len(matches) == 1:
            return matches.pop()
        return None

    def resolve_line(self, text: str) -> Optional[str]:
        """Map user input to an official line name, or None if the line is unknown."""
        key = normalize_name(text)
        for line in self.line_stations:
            if normalize_name(line) == key:
                return line
        return None
