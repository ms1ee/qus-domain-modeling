"""Subway network model built from the raw dataset.

Assigns integer numbers to stations, builds the weighted graph and provides
official-name standardization for user input.
"""

from __future__ import annotations

from typing import Iterable

from models import Edge, Graph


def standardize_station_name(user_input: str, official_names: Iterable[str]) -> str | None:
    """Map user input to an official station name.

    Matching rules, applied in order:
      1. Whitespace is normalized and exact matching is attempted.
      2. A trailing Chinese character '站' (station) is removed and matched.
      3. Case-insensitive matching (only if it is unambiguous).

    Returns:
        The official station name, or None if no match is found.
    """
    text = " ".join(str(user_input).split())
    if not text:
        return None

    candidates = [text]
    if text.endswith("站") and len(text) > 1:
        candidates.append(text[:-1].rstrip())

    names = list(official_names)
    name_set = set(names)
    for candidate in candidates:
        if candidate in name_set:
            return candidate

    for candidate in candidates:
        lowered = candidate.lower()
        matches = [n for n in names if n.lower() == lowered]
        if len(matches) == 1:
            return matches[0]
    return None


class SubwayNetwork:
    """Weighted graph model of the Beijing Subway network.

    Attributes:
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
        graph: the weighted undirected Graph.
        lines: sorted list of all line names in the network.
    """

    def __init__(self, data: dict) -> None:
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.graph = Graph()
        self.lines: list[str] = []
        self._build(data)

    def _register(self, name: str) -> int:
        """Return the number for a station name, creating it if necessary."""
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
        return self.station_to_number[name]

    def _build(self, data: dict) -> None:
        line_set: set[str] = set()

        for station in data.get("stations", []):
            name = station["name"]
            lines = [str(line) for line in station.get("lines", [])]
            self._register(name)
            merged = self.graph.get_station_lines(name)
            merged += [line for line in lines if line not in merged]
            self.graph.set_station_lines(name, merged)
            line_set.update(lines)

        for conn in data.get("connections", []):
            src = self._register(conn["source"])
            dst = self._register(conn["dest"])
            line = str(conn["line"])
            line_set.add(line)
            if src == dst:
                # Self-loops are reported by the integrity check and ignored here.
                continue
            self.graph.add_edge(Edge(src, dst, conn["distance"], line))

        self.lines = sorted(line_set)

    # ----- lookup helpers ----------------------------------------------------
    def station_names(self) -> list[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def has_station(self, name: str) -> bool:
        """Return True if `name` is an exact official station name."""
        return name in self.station_to_number

    def find_station(self, user_input: str) -> str | None:
        """Standardize user input to an official station name (or None)."""
        return standardize_station_name(user_input, self.station_to_number.keys())

    def number_of(self, name: str) -> int:
        """Return the station number for an official station name.

        Raises:
            KeyError: if the name is unknown.
        """
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name: str) -> list[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(name)
