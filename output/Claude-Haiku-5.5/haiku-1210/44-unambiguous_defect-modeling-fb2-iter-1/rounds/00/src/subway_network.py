"""Subway network model built from the raw dataset.

Assigns station numbers, builds the weighted undirected Graph, derives line
information and provides station name standardization.
"""

import re
from typing import Any, Dict, List, Optional

from models import Edge, Graph, Line, Station


def _fold(text: str) -> str:
    """Normalize a station or line name for tolerant matching."""
    return re.sub(r"[\s\-_]+", " ", text).strip().casefold()


class SubwayNetwork:
    """In-memory representation of the Beijing Subway network.

    Attributes:
        name: Human readable network name.
        data_source: Origin of the data.
        version: Dataset version string.
        stations: Mapping station name -> Station.
        lines: Mapping line name -> Line.
        station_to_number: Mapping station name -> graph vertex number.
        number_to_station: List where index is the station number.
        connections: Valid connection records (source, dest, distance, line).
        invalid_entries: Human readable descriptions of skipped/invalid data.
        graph: Weighted undirected Graph of the network.
    """

    def __init__(self, data: Dict[str, Any]) -> None:
        self.name = "Beijing Subway"
        self.data_source = "subway_data.json"
        self.version = str(data.get("version", "1.0"))
        self.stations: Dict[str, Station] = {}
        self.lines: Dict[str, Line] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: List[str] = []
        self.connections: List[Dict[str, Any]] = []
        self.invalid_entries: List[str] = []
        self.graph = Graph()
        self._folded_names: Dict[str, str] = {}
        self._build(data)

    # ------------------------------------------------------------------ build
    def _build(self, data: Dict[str, Any]) -> None:
        """Populate stations, lines, connections and the graph from raw data."""
        for entry in data.get("stations", []):
            self._add_station_entry(entry)

        for conn in data.get("connections", []):
            self._add_connection_entry(conn)

    def _add_station_entry(self, entry: Any) -> None:
        """Register a station entry from the dataset."""
        try:
            raw_name = entry["name"]
            raw_lines = entry.get("lines", [])
        except (KeyError, TypeError, AttributeError):
            self.invalid_entries.append(f"Malformed station entry skipped: {entry!r}")
            return

        if not isinstance(raw_name, str) or not raw_name.strip():
            self.invalid_entries.append(f"Station without a valid name skipped: {entry!r}")
            return
        name = " ".join(raw_name.split())
        if name in self.station_to_number:
            self.invalid_entries.append(f"Duplicate station name skipped: '{name}'")
            return

        lines: List[str] = []
        if isinstance(raw_lines, list):
            for item in raw_lines:
                line_name = str(item).strip()
                if line_name and line_name not in lines:
                    lines.append(line_name)

        number = len(self.number_to_station)
        self.station_to_number[name] = number
        self.number_to_station.append(name)
        self.stations[name] = Station(
            name=name,
            station_id=f"S{number:03d}",
            is_transfer_station=len(lines) > 1,
        )
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, lines)
        self._folded_names.setdefault(_fold(name), name)
        for line_name in lines:
            line = self.lines.setdefault(line_name, Line(line_name, line_name, []))
            line.station_sequence.append(name)

    def _add_connection_entry(self, conn: Any) -> None:
        """Register a connection entry, skipping invalid records."""
        try:
            src = " ".join(str(conn["source"]).split())
            dst = " ".join(str(conn["dest"]).split())
            distance = conn["distance"]
            line = str(conn["line"]).strip()
        except (KeyError, TypeError):
            self.invalid_entries.append(f"Malformed connection skipped: {conn!r}")
            return

        if src not in self.station_to_number or dst not in self.station_to_number:
            self.invalid_entries.append(
                f"Connection references unknown station: '{src}' - '{dst}' ({line})"
            )
            return
        if src == dst:
            self.invalid_entries.append(f"Self-loop connection skipped at '{src}'")
            return
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            self.invalid_entries.append(
                f"Invalid distance {distance!r} between '{src}' and '{dst}'"
            )
            return

        a = self.station_to_number[src]
        b = self.station_to_number[dst]
        self.graph.add_edge(Edge(a, b, float(distance), line))
        self.lines.setdefault(line, Line(line, line, []))
        self.connections.append(
            {"source": src, "dest": dst, "distance": float(distance), "line": line}
        )

    # --------------------------------------------------------------- queries
    def standardize_name(self, raw: Any) -> Optional[str]:
        """Map a user supplied station name to the official name.

        Matching is tolerant to surrounding/inner whitespace, case, hyphens,
        underscores and a trailing "Station" word. Returns None if no match.
        """
        if not isinstance(raw, str):
            return None
        cleaned = " ".join(raw.split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        folded = _fold(cleaned)
        if folded in self._folded_names:
            return self._folded_names[folded]
        if folded.endswith(" station"):
            trimmed = folded[: -len(" station")]
            return self._folded_names.get(trimmed)
        return None

    def has_station(self, name: str) -> bool:
        """Return True if the exact official station name exists."""
        return name in self.station_to_number

    def station_number(self, name: str) -> int:
        """Return the graph vertex number of an official station name."""
        try:
            return self.station_to_number[name]
        except KeyError as exc:
            raise ValueError(f"Unknown station: '{name}'") from exc

    def station_name(self, number: int) -> str:
        """Return the official station name for a graph vertex number."""
        return self.number_to_station[number]

    def lines_of(self, station_name: str) -> List[str]:
        """Return the lines serving a station."""
        return self.graph.get_station_lines(station_name)

    def transfer_stations(self) -> List[str]:
        """Return names of stations served by more than one line."""
        return [name for name, station in self.stations.items() if station.is_transfer_station]

    def line_names(self) -> List[str]:
        """Return all line names sorted alphabetically."""
        return sorted(self.lines)

    def get_line(self, name: str) -> Optional[Line]:
        """Return the Line object with the given name, or None."""
        return self.lines.get(name)

    def find_line(self, name: str) -> Optional[str]:
        """Return the canonical line name matching ``name`` (case-insensitive)."""
        if name in self.lines:
            return name
        folded = _fold(name)
        for line_name in self.lines:
            if _fold(line_name) == folded:
                return line_name
        return None

    @property
    def station_count(self) -> int:
        """Number of stations in the network."""
        return len(self.number_to_station)

    @property
    def connection_count(self) -> int:
        """Number of valid connections in the network."""
        return len(self.connections)
