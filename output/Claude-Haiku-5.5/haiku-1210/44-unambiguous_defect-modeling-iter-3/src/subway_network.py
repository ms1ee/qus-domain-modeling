"""Subway network data management.

Holds stations, lines and connections, maps station names to station numbers,
builds the weighted undirected ``Graph``, and supports data updates (adding
lines, modifying stations, and updating distances). Every update rebuilds the
graph from the stored records so the graph is always consistent.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from models import Edge, Graph, Line

DEFAULT_NETWORK_NAME = "Beijing Subway"
DEFAULT_DATA_SOURCE = "subway_data.json"

_LINE_ALIASES = {
    "昌平": "changping",
    "亦庄": "yizhuang",
    "房山": "fangshan",
    "机场": "airport",
}


def canonical_line_name(name: str) -> str:
    """Reduce a line name to a comparable key.

    Examples: ``"Line 1"``, ``"1号线"`` -> ``"1"``; ``"Changping Line"``,
    ``"昌平线"`` -> ``"changping"``.
    """
    text = str(name).strip().lower()
    for token in ("line", "号线", "线", " ", "-", "_"):
        text = text.replace(token, "")
    return _LINE_ALIASES.get(text, text)


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be resolved."""


class LineNotFoundError(LookupError):
    """Raised when a line name cannot be resolved."""


class NetworkUpdateError(ValueError):
    """Raised when a data update request is invalid."""


def _clean(value: Any) -> str:
    """Collapse whitespace and strip a name."""
    return " ".join(str(value).split())


def _validate_distance(distance: Any) -> float:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise NetworkUpdateError("distance must be a positive number of meters")
    return distance


class SubwayNetwork:
    """The Beijing Subway network model used by queries and checks."""

    def __init__(self, name: str = DEFAULT_NETWORK_NAME, data_source: str = DEFAULT_DATA_SOURCE) -> None:
        self.name = name
        self.data_source = data_source
        self._station_lines: Dict[str, List[str]] = {}
        self._connections: List[Dict[str, Any]] = []
        self.undeclared_stations: List[str] = []
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph = Graph()

    # ----- construction ------------------------------------------------------
    @classmethod
    def from_data(
        cls,
        data: Mapping[str, Any],
        name: str = DEFAULT_NETWORK_NAME,
        data_source: str = DEFAULT_DATA_SOURCE,
    ) -> "SubwayNetwork":
        """Build a network from the parsed ``subway_data.json`` content."""
        network = cls(name, data_source)
        for item in data.get("stations", []):
            station = _clean(item["name"])
            lines = [_clean(line) for line in item.get("lines", []) if _clean(line)]
            if station in network._station_lines:
                for line in lines:
                    if line not in network._station_lines[station]:
                        network._station_lines[station].append(line)
            else:
                network._station_lines[station] = list(dict.fromkeys(lines))

        for conn in data.get("connections", []):
            source = _clean(conn["source"])
            dest = _clean(conn["dest"])
            line = _clean(conn["line"])
            for endpoint in (source, dest):
                if endpoint not in network._station_lines:
                    network._station_lines[endpoint] = [line]
                    network.undeclared_stations.append(endpoint)
            network._connections.append(
                {"source": source, "dest": dest, "distance": conn["distance"], "line": line}
            )
        network.rebuild()
        return network

    def rebuild(self) -> None:
        """Rebuild station numbers and the graph from the stored records."""
        names = list(self._station_lines)
        self.station_to_number = {name: index for index, name in enumerate(names)}
        self.number_to_station = {index: name for name, index in self.station_to_number.items()}

        graph = Graph()
        for name in names:
            number = self.station_to_number[name]
            graph.add_vertex(number)
            graph.set_station_lines(name, self._station_lines[name])
        for conn in self._connections:
            graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )
        self.graph = graph

    # ----- lookups -----------------------------------------------------------
    def resolve_station(self, raw: str) -> str:
        """Return the official station name for user input.

        Accepts surrounding whitespace, an optional trailing "站", and
        case-insensitive Latin names.

        Raises:
            StationNotFoundError: If no unique station matches.
        """
        text = _clean(raw)
        if not text:
            raise StationNotFoundError(raw)
        candidates = [text]
        if text.endswith("站") and len(text) > 1:
            candidates.append(text[:-1])
        else:
            candidates.append(text + "站")
        for candidate in candidates:
            if candidate in self.station_to_number:
                return candidate

        folded = text.casefold().replace(" ", "")
        matches = [name for name in self.station_to_number if name.casefold().replace(" ", "") == folded]
        if len(matches) == 1:
            return matches[0]
        raise StationNotFoundError(text)

    def station_exists(self, name: str) -> bool:
        """Return True if the name resolves to a station."""
        try:
            self.resolve_station(name)
        except StationNotFoundError:
            return False
        return True

    def number_of(self, name: str) -> int:
        """Return the station number for a station name (after resolution)."""
        return self.station_to_number[self.resolve_station(name)]

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def declared_lines(self, name: str) -> List[str]:
        """Return the lines declared for an exact station name (no resolution)."""
        return list(self._station_lines.get(name, []))

    def station_lines_of(self, name: str) -> List[str]:
        """Return the declared lines of a station after name resolution."""
        return list(self._station_lines[self.resolve_station(name)])

    def station_names(self) -> List[str]:
        """Return all station names."""
        return list(self._station_lines)

    def connections(self) -> List[Dict[str, Any]]:
        """Return copies of all connection records."""
        return [dict(conn) for conn in self._connections]

    @property
    def station_count(self) -> int:
        """Number of stations."""
        return len(self._station_lines)

    @property
    def connection_count(self) -> int:
        """Number of connections."""
        return len(self._connections)

    def transfer_stations(self) -> List[str]:
        """Return the names of stations served by more than one line."""
        return [name for name, lines in self._station_lines.items() if len(set(lines)) > 1]

    def line_names(self) -> List[str]:
        """Return all distinct line names in first-seen order."""
        names: List[str] = []
        seen: set = set()
        for conn in self._connections:
            if conn["line"] not in seen:
                seen.add(conn["line"])
                names.append(conn["line"])
        for lines in self._station_lines.values():
            for line in lines:
                if line not in seen:
                    seen.add(line)
                    names.append(line)
        return names

    def resolve_line(self, raw: str) -> str:
        """Return the official line name matching user input.

        Raises:
            LineNotFoundError: If no line matches.
        """
        key = canonical_line_name(raw)
        for name in self.line_names():
            if canonical_line_name(name) == key:
                return name
        raise LineNotFoundError(f"Line '{_clean(raw)}' does not exist")

    def line_stations(self, line_name: str) -> List[str]:
        """Return the ordered station sequence of a line, derived from its connections."""
        conns = [conn for conn in self._connections if conn["line"] == line_name]
        if not conns:
            return []
        adjacency: Dict[str, List[str]] = {}
        for conn in conns:
            adjacency.setdefault(conn["source"], []).append(conn["dest"])
            adjacency.setdefault(conn["dest"], []).append(conn["source"])
        start = next((name for name, nbrs in adjacency.items() if len(nbrs) == 1), next(iter(adjacency)))
        order: List[str] = []
        visited = {start}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            order.append(node)
            for nxt in adjacency[node]:
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        return order

    def lines(self) -> List[Line]:
        """Return all lines with their station sequences."""
        result = []
        for name in self.line_names():
            sequence = self.line_stations(name)
            if sequence:
                result.append(Line(name, canonical_line_name(name), sequence))
        return result

    # ----- updates -----------------------------------------------------------
    def add_line(self, name: str, stations: Sequence[str], distances: Sequence[float]) -> None:
        """Add a new line.

        Args:
            name: New line name (must not clash with an existing line).
            stations: Ordered station names. Unknown stations are created.
            distances: Distances in meters between consecutive stations.

        Raises:
            NetworkUpdateError: If the request is invalid.
        """
        name = _clean(name)
        if not name:
            raise NetworkUpdateError("line name cannot be empty")
        if canonical_line_name(name) in {canonical_line_name(existing) for existing in self.line_names()}:
            raise NetworkUpdateError(f"line '{name}' already exists")
        cleaned = [_clean(station) for station in stations]
        if len(cleaned) < 2:
            raise NetworkUpdateError("a line needs at least two stations")
        if len(set(cleaned)) != len(cleaned):
            raise NetworkUpdateError("a line cannot repeat a station")
        if len(distances) != len(cleaned) - 1:
            raise NetworkUpdateError("distances must match the number of consecutive station pairs")
        checked = [_validate_distance(distance) for distance in distances]

        for station in cleaned:
            if station not in self._station_lines:
                self._station_lines[station] = [name]
            elif name not in self._station_lines[station]:
                self._station_lines[station].append(name)
        for index, distance in enumerate(checked):
            self._connections.append(
                {"source": cleaned[index], "dest": cleaned[index + 1], "distance": distance, "line": name}
            )
        self.rebuild()

    def update_station(self, name: str, new_name: Optional[str] = None, lines: Optional[Iterable[str]] = None) -> str:
        """Rename a station and/or replace its declared lines.

        Returns:
            The station's name after the update.
        """
        current = self.resolve_station(name)
        target = _clean(new_name) if new_name else current
        if target != current and target in self._station_lines:
            raise NetworkUpdateError(f"station '{target}' already exists")

        if target != current:
            renamed: Dict[str, List[str]] = {}
            for key, value in self._station_lines.items():
                renamed[target if key == current else key] = value
            self._station_lines = renamed
            for conn in self._connections:
                if conn["source"] == current:
                    conn["source"] = target
                if conn["dest"] == current:
                    conn["dest"] = target
            if current in self.undeclared_stations:
                self.undeclared_stations = [target if s == current else s for s in self.undeclared_stations]

        if lines is not None:
            cleaned = list(dict.fromkeys(_clean(line) for line in lines if _clean(line)))
            if not cleaned:
                raise NetworkUpdateError("a station must belong to at least one line")
            self._station_lines[target] = cleaned
        self.rebuild()
        return target

    def update_distance(
        self,
        station_a: str,
        station_b: str,
        distance: float,
        line: Optional[str] = None,
    ) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of connections updated.

        Raises:
            NetworkUpdateError: If no matching connection exists.
        """
        a = self.resolve_station(station_a)
        b = self.resolve_station(station_b)
        _validate_distance(distance)
        line_name = self.resolve_line(line) if line else None
        matched = [
            conn
            for conn in self._connections
            if {conn["source"], conn["dest"]} == {a, b} and (line_name is None or conn["line"] == line_name)
        ]
        if not matched:
            raise NetworkUpdateError(f"no connection between '{a}' and '{b}'")
        for conn in matched:
            conn["distance"] = distance
        self.rebuild()
        return len(matched)
