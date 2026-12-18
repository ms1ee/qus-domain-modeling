"""Subway network model: station numbering, graph construction and data updates."""

import re
from typing import Dict, List, Optional, Sequence

from .data_loader import DATA_FILE_PATH, load_subway_data
from .models import Edge, Graph

_WHITESPACE_RE = re.compile(r"\s+")
_STATION_SUFFIX = "站"


def normalize_station_name(name: str) -> str:
    """Normalize a station name for lookup: drop whitespace, a trailing "站", and case."""
    text = _WHITESPACE_RE.sub("", name or "")
    if len(text) > 1 and text.endswith(_STATION_SUFFIX):
        text = text[:-1]
    return text.lower()


def _validate_distance(distance) -> int:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if distance <= 0:
        raise ValueError("distance must be positive")
    return int(distance)


class SubwayNetwork:
    """The Beijing Subway network as a weighted graph plus station metadata.

    Station numbers are assigned here (sorted by station name), and the
    ``graph`` attribute stores the weighted undirected adjacency lists.
    """

    def __init__(self, data: Optional[dict] = None, data_source: str = DATA_FILE_PATH) -> None:
        if data is None:
            data = load_subway_data(data_source)
        self.name = "Beijing Subway"
        self.data_source = str(data_source)
        self.version = str(data.get("version", "1.0"))
        self._stations: Dict[str, List[str]] = {}
        self._connections: List[dict] = []
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph = Graph()
        self._normalized_index: Dict[str, str] = {}
        self._load(data)
        self.rebuild()

    # ----------------------------------------------------------------- loading
    def _load(self, data: dict) -> None:
        """Ingest raw station and connection records."""
        for entry in data.get("stations", []):
            name = str(entry["name"]).strip()
            lines = [str(line).strip() for line in entry.get("lines", [])]
            existing = self._stations.setdefault(name, [])
            for line in lines:
                if line not in existing:
                    existing.append(line)

        for conn in data.get("connections", []):
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            distance = int(conn["distance"])
            for name in (src, dst):
                self._stations.setdefault(name, [])
                if not self._stations[name]:
                    # Station only known from connections: assume it is on that line.
                    self._stations[name].append(line)
            self._connections.append(
                {"source": src, "dest": dst, "distance": distance, "line": line}
            )

    def rebuild(self) -> None:
        """Recreate station numbering, the graph and the name index from current data."""
        self.station_to_number = {}
        self.number_to_station = {}
        self._normalized_index = {}
        self.graph = Graph()
        for number, name in enumerate(sorted(self._stations)):
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, self._stations[name])
            self._normalized_index.setdefault(normalize_station_name(name), name)
        for conn in self._connections:
            if conn["source"] == conn["dest"]:
                continue  # Reported by the integrity checker; never added to the graph.
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

    # ------------------------------------------------------------------ queries
    def resolve_station(self, name: str) -> Optional[str]:
        """Return the official station name matching ``name``, or None if unknown."""
        if name in self._stations:
            return name
        return self._normalized_index.get(normalize_station_name(name))

    def has_station(self, name: str) -> bool:
        """Return True if the station exists (after name standardization)."""
        return self.resolve_station(name) is not None

    def _require_station(self, name: str) -> str:
        official = self.resolve_station(name)
        if official is None:
            raise ValueError(f"Station '{name}' does not exist")
        return official

    def number_of(self, name: str) -> int:
        """Return the graph number of a station."""
        return self.station_to_number[self._require_station(name)]

    def name_of(self, number: int) -> str:
        """Return the station name for a graph number."""
        return self.number_to_station[number]

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return list(self._stations[self._require_station(name)])

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is an interchange (served by several lines)."""
        return len(self._stations[self._require_station(name)]) > 1

    def station_names(self) -> List[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self._stations)

    def line_names(self) -> List[str]:
        """Return all line names sorted alphabetically."""
        names = set()
        for lines in self._stations.values():
            names.update(lines)
        for conn in self._connections:
            names.add(conn["line"])
        return sorted(names)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the names of stations served by ``line``, sorted alphabetically."""
        return sorted(name for name, lines in self._stations.items() if line in lines)

    def connections(self) -> List[dict]:
        """Return copies of all connection records."""
        return [dict(conn) for conn in self._connections]

    def to_dict(self) -> dict:
        """Return the network in the same structure as subway_data.json."""
        return {
            "stations": [
                {"name": name, "lines": list(self._stations[name])}
                for name in sorted(self._stations)
            ],
            "connections": [dict(conn) for conn in self._connections],
        }

    # ------------------------------------------------------------------ updates
    def add_line(self, line_name: str, station_names: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line as a chain of stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered station names; unknown names create new stations.
            distances: Distances in meters between consecutive stations.
        """
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        names = [name.strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("Exactly one distance per consecutive station pair is required")
        clean_distances = [_validate_distance(d) for d in distances]

        for name in names:
            lines = self._stations.setdefault(name, [])
            if line_name not in lines:
                lines.append(line_name)
        for i, distance in enumerate(clean_distances):
            self._connections.append(
                {"source": names[i], "dest": names[i + 1], "distance": distance, "line": line_name}
            )
        self.rebuild()

    def modify_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[Sequence[str]] = None) -> str:
        """Rename a station and/or replace its line list. Returns the resulting name."""
        old = self._require_station(name)
        target = old
        if new_name is not None and new_name.strip() and new_name.strip() != old:
            target = new_name.strip()
            if target in self._stations:
                raise ValueError(f"Station '{target}' already exists")
            self._stations[target] = self._stations.pop(old)
            for conn in self._connections:
                if conn["source"] == old:
                    conn["source"] = target
                if conn["dest"] == old:
                    conn["dest"] = target
        if lines is not None:
            cleaned: List[str] = []
            for line in lines:
                line = line.strip()
                if line and line not in cleaned:
                    cleaned.append(line)
            if not cleaned:
                raise ValueError("A station must belong to at least one line")
            self._stations[target] = cleaned
        self.rebuild()
        return target

    def update_distance(self, station_a: str, station_b: str, distance: int) -> int:
        """Update the distance of every connection between two adjacent stations.

        Returns the number of connections updated.
        """
        a = self._require_station(station_a)
        b = self._require_station(station_b)
        new_distance = _validate_distance(distance)
        matched = 0
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {a, b}:
                conn["distance"] = new_distance
                matched += 1
        if matched == 0:
            raise ValueError(f"No connection exists between '{a}' and '{b}'")
        self.rebuild()
        return matched
