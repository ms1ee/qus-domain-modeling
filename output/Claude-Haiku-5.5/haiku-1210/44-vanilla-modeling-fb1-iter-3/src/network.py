"""Subway network construction and station name management.

``SubwayNetwork`` converts the raw dataset dictionary into a ``Graph``,
assigns station numbers, keeps the station-name/number mappings and the
line membership information, and standardises user-supplied station names.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from models import Edge, Graph


def _clean(value: object) -> str:
    """Trim a name and collapse internal whitespace."""
    if value is None:
        return ""
    return " ".join(str(value).split())


def _normalise(name: str) -> str:
    """Return a lookup key: case-folded, without spaces."""
    return name.casefold().replace(" ", "")


class SubwayNetwork:
    """The Beijing Subway network as a weighted undirected graph.

    Attributes:
        graph: The ``Graph`` instance with station numbers as nodes.
    """

    def __init__(self) -> None:
        self.graph: Graph = Graph()
        self._station_to_number: Dict[str, int] = {}
        self._number_to_station: Dict[int, str] = {}
        self._station_lines: Dict[str, List[str]] = {}
        self._line_stations: Dict[str, List[str]] = {}
        self._line_order: List[str] = []
        self._seen_connections: Set[Tuple[frozenset, str]] = set()
        self._name_index: Dict[str, str] = {}

    # ----- construction -----------------------------------------------------
    @classmethod
    def from_data(cls, data: dict) -> "SubwayNetwork":
        """Build the network from the dataset dictionary.

        Args:
            data: Dictionary with ``stations`` and ``connections`` lists.

        Raises:
            ValueError: If an entry is missing required fields or is invalid.
        """
        if not isinstance(data, dict):
            raise ValueError("Network data must be a dictionary")
        network = cls()

        for entry in data.get("stations", []) or []:
            name = _clean(entry.get("name"))
            if not name:
                raise ValueError("A station entry has no name")
            network._register_station(name)
            for line in entry.get("lines", []) or []:
                network._attach_line(name, _clean(line))

        for conn in data.get("connections", []) or []:
            src = _clean(conn.get("source"))
            dst = _clean(conn.get("dest"))
            line = _clean(conn.get("line"))
            distance = conn.get("distance")
            if not src or not dst or not line:
                raise ValueError(f"Incomplete connection entry: {conn!r}")
            if src == dst:
                raise ValueError(f"Connection from a station to itself: {src}")
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                raise ValueError(f"Invalid distance for {src}-{dst}: {distance!r}")
            network._register_station(src)
            network._register_station(dst)
            network._attach_line(src, line)
            network._attach_line(dst, line)
            network._add_connection(src, dst, line, distance)

        for name, lines in network._station_lines.items():
            network.graph.set_station_lines(name, lines)
        return network

    def _register_station(self, name: str) -> None:
        """Assign a station number to ``name`` if it is new."""
        if name in self._station_to_number:
            return
        number = len(self._station_to_number)
        self._station_to_number[name] = number
        self._number_to_station[number] = name
        self._station_lines[name] = []
        self.graph.add_node(number)
        self._name_index.setdefault(_normalise(name), name)
        self._name_index.setdefault(_normalise(name).removesuffix("站"), name)

    def _attach_line(self, name: str, line: str) -> None:
        """Record that station ``name`` is served by ``line``."""
        if not line:
            return
        if line not in self._line_order:
            self._line_order.append(line)
            self._line_stations[line] = []
        if line not in self._station_lines[name]:
            self._station_lines[name].append(line)
        if name not in self._line_stations[line]:
            self._line_stations[line].append(name)

    def _add_connection(self, src: str, dst: str, line: str, distance: float) -> None:
        """Add an undirected edge unless the same connection already exists."""
        key = (frozenset((src, dst)), line)
        if key in self._seen_connections:
            return
        self._seen_connections.add(key)
        self.graph.add_edge(
            Edge(
                self._station_to_number[src],
                self._station_to_number[dst],
                distance,
                line,
            )
        )

    # ----- queries ----------------------------------------------------------
    @property
    def station_to_number(self) -> Dict[str, int]:
        """Mapping from station name to station number."""
        return self._station_to_number

    def has_station(self, name: str) -> bool:
        """Return True if the exact station name exists."""
        return name in self._station_to_number

    def station_number(self, name: str) -> int:
        """Return the station number of an official station name.

        Raises:
            KeyError: If the station does not exist.
        """
        if name not in self._station_to_number:
            raise KeyError(f"Unknown station '{name}'")
        return self._station_to_number[name]

    def station_name(self, number: int) -> str:
        """Return the official station name for a station number."""
        if number not in self._number_to_station:
            raise KeyError(f"Unknown station number {number}")
        return self._number_to_station[number]

    def station_lines(self, name: str) -> List[str]:
        """Return a copy of the lines serving a station."""
        if name not in self._station_lines:
            raise KeyError(f"Unknown station '{name}'")
        return list(self._station_lines[name])

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.station_lines(name)) > 1

    def station_names(self) -> List[str]:
        """Return all official station names in numbering order."""
        return list(self._station_to_number.keys())

    def line_names(self) -> List[str]:
        """Return all line names in order of first appearance."""
        return list(self._line_order)

    def line_stations(self, line: str) -> List[str]:
        """Return the stations served by a line."""
        return list(self._line_stations.get(line, []))

    def resolve_station_name(self, raw: str) -> Optional[str]:
        """Standardise a user-supplied station name.

        Matching ignores case, whitespace and an optional trailing "站".

        Returns:
            The official station name, or None if no station matches.
        """
        text = _clean(raw)
        if not text:
            return None
        if text in self._station_to_number:
            return text
        key = _normalise(text)
        for candidate in (key, key.removesuffix("站"), key + "站"):
            if candidate in self._name_index:
                return self._name_index[candidate]
        return None
