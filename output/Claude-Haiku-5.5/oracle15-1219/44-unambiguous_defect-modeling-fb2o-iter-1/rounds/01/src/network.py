"""Subway network management: station registry, line registry and graph.

``SubwayNetwork`` assigns station numbers (the caller of ``Graph``), maintains
the ``station_to_number`` mapping and the ``graph`` structure, and supports the
data update operations described in the PRD (adding lines, modifying stations,
updating distances).
"""

from __future__ import annotations

import math
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping, Optional

from models import Edge, Graph, normalize_line

STATION_NUMBER_WIDTH: int = 4
STATION_SUFFIX: str = "站"


def _clean_name(name: Any) -> str:
    """Normalise a station name by NFKC form and whitespace collapsing."""
    if not isinstance(name, str):
        raise ValueError("Station name must be a string")
    text = unicodedata.normalize("NFKC", name).strip()
    text = " ".join(text.split())
    if not text:
        raise ValueError("Station name must not be empty")
    return text


def _lookup_key(name: str) -> str:
    """Return the case- and whitespace-insensitive lookup key of a name."""
    text = unicodedata.normalize("NFKC", name)
    return "".join(text.split()).lower()


class SubwayNetwork:
    """Container for stations, lines and the weighted undirected graph.

    Attributes:
        graph: The ``Graph`` holding adjacency and station-line information.
        station_to_number: Mapping from station name to station number.
        number_to_station: Mapping from station number to station name.
        line_stations: Mapping from line name to ordered list of station names.
    """

    def __init__(self) -> None:
        self.graph = Graph()
        self.station_to_number: Dict[str, str] = {}
        self.number_to_station: Dict[str, str] = {}
        self.line_stations: Dict[str, List[str]] = {}
        self._next_index: int = 1
        self._lookup: Dict[str, str] = {}

    # ------------------------------------------------------------------ build
    @classmethod
    def from_raw(cls, raw: Mapping[str, Any]) -> "SubwayNetwork":
        """Build a network from the decoded ``subway_data.json`` structure."""
        network = cls()
        for entry in raw.get("stations", []):
            network.add_station(entry["name"], entry.get("lines", []))
        for entry in raw.get("connections", []):
            network.add_connection(
                entry["source"], entry["dest"], entry["distance"], entry["line"]
            )
        return network

    def to_raw(self) -> Dict[str, Any]:
        """Export the network in the ``subway_data.json`` structure."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines.get(name, []))}
            for name in self.station_names()
        ]
        connections = []
        for edge in self.graph.edges():
            distance = float(edge.distance)
            connections.append(
                {
                    "source": self.name_of(edge.source),
                    "dest": self.name_of(edge.dest),
                    "distance": int(distance) if distance.is_integer() else distance,
                    "line": edge.line,
                }
            )
        return {"stations": stations, "connections": connections}

    # --------------------------------------------------------------- updates
    def add_station(self, name: str, lines: Iterable[str] = ()) -> str:
        """Add a station (or merge lines into an existing one) and return its number."""
        canonical = _clean_name(name)
        if canonical not in self.station_to_number:
            number = f"{self._next_index:0{STATION_NUMBER_WIDTH}d}"
            self._next_index += 1
            self.station_to_number[canonical] = number
            self.number_to_station[number] = canonical
            self._lookup[_lookup_key(canonical)] = canonical
            self.graph.add_node(number)
            self.graph.set_station_lines(canonical, [])

        merged = list(self.graph.station_lines.get(canonical, []))
        for line in lines:
            line_name = str(line).strip()
            if not line_name:
                continue
            if line_name not in merged:
                merged.append(line_name)
            self._register_line_station(line_name, canonical)
        self.graph.set_station_lines(canonical, merged)
        return self.station_to_number[canonical]

    def add_connection(self, source: str, dest: str, distance: Any, line: str) -> Edge:
        """Add a connection between two adjacent stations on ``line``."""
        line_name = str(line).strip()
        if not line_name:
            raise ValueError("Connection line must not be empty")
        if isinstance(distance, bool):
            raise ValueError("Distance must be numeric")
        try:
            value = float(distance)
        except (TypeError, ValueError):
            raise ValueError("Distance must be numeric") from None
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Distance must be a positive number of meters")

        source_number = self.add_station(source, [line_name])
        dest_number = self.add_station(dest, [line_name])
        if source_number == dest_number:
            raise ValueError("A connection must join two different stations")

        edge = Edge(source_number, dest_number, value, line_name)
        self.graph.add_edge(edge)
        self._register_line_station(line_name, self.number_to_station[source_number])
        self._register_line_station(line_name, self.number_to_station[dest_number])
        return edge

    def add_line(self, line_name: str, station_names: List[str], distances: List[Any]) -> int:
        """Add a new line from an ordered station list and consecutive distances.

        Returns:
            The number of connections added.
        """
        name = str(line_name).strip()
        if not name:
            raise ValueError("Line name must not be empty")
        if name in self.line_stations:
            raise ValueError(f"Line '{name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for index, distance in enumerate(distances):
            self.add_connection(station_names[index], station_names[index + 1], distance, name)
        return len(distances)

    def update_station_lines(self, name: str, lines: Iterable[str]) -> None:
        """Replace the set of lines serving an existing station."""
        canonical = self._require(name)
        cleaned = []
        for line in lines:
            line_name = str(line).strip()
            if line_name and line_name not in cleaned:
                cleaned.append(line_name)
        if not cleaned:
            raise ValueError("A station must be served by at least one line")
        self.graph.set_station_lines(canonical, cleaned)
        for line_name in cleaned:
            self._register_line_station(line_name, canonical)

    def rename_station(self, old_name: str, new_name: str) -> None:
        """Rename an existing station while keeping its number and connections."""
        old_canonical = self._require(old_name)
        new_canonical = _clean_name(new_name)
        if new_canonical == old_canonical:
            return
        new_key = _lookup_key(new_canonical)
        if new_key in self._lookup and self._lookup[new_key] != old_canonical:
            raise ValueError(f"Station '{new_canonical}' already exists")

        number = self.station_to_number.pop(old_canonical)
        del self._lookup[_lookup_key(old_canonical)]
        self.station_to_number[new_canonical] = number
        self.number_to_station[number] = new_canonical
        self._lookup[new_key] = new_canonical
        self.graph.rename_station(old_canonical, new_canonical)
        for stations in self.line_stations.values():
            for index, station in enumerate(stations):
                if station == old_canonical:
                    stations[index] = new_canonical

    def update_distance(
        self, station_a: str, station_b: str, distance: Any, line: Optional[str] = None
    ) -> int:
        """Update the distance between two adjacent stations.

        Returns:
            The number of edges updated.
        """
        a = self._require(station_a)
        b = self._require(station_b)
        try:
            value = float(distance)
        except (TypeError, ValueError):
            raise ValueError("Distance must be numeric") from None
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Distance must be a positive number of meters")
        edges = self.graph.find_edges(
            self.station_to_number[a], self.station_to_number[b], line
        )
        if not edges:
            raise ValueError(f"No connection between '{a}' and '{b}'")
        for edge in edges:
            edge.distance = value
        return len(edges)

    # --------------------------------------------------------------- queries
    def resolve_station(self, text: Any) -> Optional[str]:
        """Return the canonical station name for user input, or None if unknown.

        Accepts names with or without the trailing "站" and ignores case and spaces.
        """
        if not isinstance(text, str):
            return None
        key = _lookup_key(text)
        if not key:
            return None
        candidates = [key]
        if key.endswith(STATION_SUFFIX):
            candidates.append(key[: -len(STATION_SUFFIX)])
        candidates.append(key + STATION_SUFFIX)
        for candidate in candidates:
            if candidate and candidate in self._lookup:
                return self._lookup[candidate]
        return None

    def number_of(self, name: str) -> str:
        """Return the station number of a canonical station name."""
        return self.station_to_number[name]

    def name_of(self, number: str) -> str:
        """Return the station name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer(self, name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def station_names(self) -> List[str]:
        """Return all station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def all_lines(self) -> List[str]:
        """Return all line names, sorted."""
        return sorted(self.line_stations.keys())

    def stations_on_line(self, line: str) -> List[str]:
        """Return the stations served by a line (in registration order)."""
        return list(self.line_stations.get(line, []))

    # ---------------------------------------------------------------- helpers
    def _require(self, name: str) -> str:
        """Resolve a station name or raise ``ValueError`` if it does not exist."""
        canonical = self.resolve_station(name)
        if canonical is None:
            raise ValueError(f"Station '{name}' does not exist")
        return canonical

    def _register_line_station(self, line: str, station: str) -> None:
        """Record that ``station`` is served by ``line``."""
        stations = self.line_stations.setdefault(line, [])
        if station not in stations:
            stations.append(station)
