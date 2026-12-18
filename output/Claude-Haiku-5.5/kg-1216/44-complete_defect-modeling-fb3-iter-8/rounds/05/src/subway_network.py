"""Subway network model.

``SubwayNetwork`` keeps the editable station / connection records, assigns
station numbers, and builds the weighted ``Graph`` used by the path finder.
Every modification rebuilds the graph so that it always reflects the records.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from .errors import DataUpdateError
from .models import Edge, Graph, Station

STATION_NUMBER_PREFIX = "S"


def normalize_station_name(name: str) -> str:
    """Normalize a station name for lenient matching.

    Whitespace is removed, case is ignored and a trailing Chinese "站" suffix
    is dropped, so "Xisi", "xisi " and "Xisi站" all match the same station.
    """
    text = "".join(name.split()).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


def coerce_distance(value) -> Optional[float]:
    """Return ``value`` as a positive finite float in meters, or None if invalid."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return float(value)


def _clean_lines(values: Sequence) -> List[str]:
    """Strip, de-duplicate and keep the order of line names."""
    cleaned = [str(value).strip() for value in values if str(value).strip()]
    return list(dict.fromkeys(cleaned))


def _json_number(value):
    """Represent integral floats as ints for clean JSON output."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


class SubwayNetwork:
    """Editable subway network backed by a weighted undirected ``Graph``.

    Attributes:
        station_to_number: Mapping from official station name to station number.
        number_to_name: Mapping from station number to official station name.
        graph: The weighted graph (vertices are station numbers).
        build_warnings: Problems found while building the graph (e.g. connections
            referring to unknown stations). Refreshed on every rebuild.
    """

    def __init__(self, data: dict) -> None:
        self._stations: List[dict] = []
        self._connections: List[dict] = []
        self.station_to_number: Dict[str, str] = {}
        self.number_to_name: Dict[str, str] = {}
        self.graph: Graph = Graph()
        self.build_warnings: List[str] = []
        self._normalized_index: Dict[str, str] = {}
        self._load_raw(data)
        self.rebuild()

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    def _load_raw(self, data: dict) -> None:
        """Copy raw station and connection records into internal storage."""
        seen: Dict[str, dict] = {}
        for raw in data.get("stations", []):
            if not isinstance(raw, dict):
                continue
            name = str(raw.get("name", "")).strip()
            if not name:
                continue
            lines = _clean_lines(raw.get("lines", []))
            if name in seen:
                for line in lines:
                    if line not in seen[name]["lines"]:
                        seen[name]["lines"].append(line)
                continue
            entry = {"name": name, "lines": lines}
            seen[name] = entry
            self._stations.append(entry)

        for raw in data.get("connections", []):
            if not isinstance(raw, dict):
                continue
            self._connections.append({
                "source": str(raw.get("source", "")).strip(),
                "dest": str(raw.get("dest", "")).strip(),
                "distance": raw.get("distance"),
                "line": str(raw.get("line", "")).strip(),
            })

    def rebuild(self) -> None:
        """Recreate station numbers, the station mapping and the graph."""
        graph = Graph()
        station_to_number: Dict[str, str] = {}
        number_to_name: Dict[str, str] = {}
        normalized: Dict[str, str] = {}

        for index, entry in enumerate(self._stations, start=1):
            name = entry["name"]
            number = f"{STATION_NUMBER_PREFIX}{index:03d}"
            station_to_number[name] = number
            number_to_name[number] = name
            normalized.setdefault(normalize_station_name(name), name)
            graph.add_vertex(number)
            graph.set_station_lines(name, entry["lines"])

        warnings: List[str] = []
        for conn in self._connections:
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            if source not in station_to_number or dest not in station_to_number:
                warnings.append(
                    f"Connection '{source}' - '{dest}' ({line}) references an unknown station")
                continue
            if source == dest:
                warnings.append(f"Connection of station '{source}' links the station to itself")
                continue
            distance = coerce_distance(conn["distance"])
            if distance is None:
                warnings.append(
                    f"Connection '{source}' - '{dest}' ({line}) has an invalid distance "
                    f"{conn['distance']!r}")
                continue
            graph.add_edge(Edge(station_to_number[source], station_to_number[dest],
                                distance, line))

        self.graph = graph
        self.station_to_number = station_to_number
        self.number_to_name = number_to_name
        self._normalized_index = normalized
        self.build_warnings = warnings

    # ------------------------------------------------------------------ #
    # Read access
    # ------------------------------------------------------------------ #
    def station_names(self) -> List[str]:
        """Return all official station names, sorted alphabetically."""
        return sorted(self.station_to_number)

    def has_station(self, name: str) -> bool:
        """Return True if ``name`` is an official station name."""
        return name in self.station_to_number

    def standardize_station_name(self, user_input: str) -> Optional[str]:
        """Map user input to the official station name, or None if unknown."""
        text = (user_input or "").strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        return self._normalized_index.get(normalize_station_name(text))

    def get_station(self, name: str) -> Station:
        """Return the ``Station`` object for an official station name.

        Raises:
            KeyError: If the station is unknown.
        """
        number = self.station_to_number[name]
        lines = self.graph.station_lines.get(name, [])
        return Station(name=name, number=number, is_transfer=len(lines) > 1)

    def get_station_lines(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def transfer_stations(self) -> List[str]:
        """Return the names of stations served by more than one line."""
        return [name for name in self.station_names() if len(self.get_station_lines(name)) > 1]

    def line_names(self) -> List[str]:
        """Return every line name known to the network, sorted."""
        names = set()
        for entry in self._stations:
            names.update(entry["lines"])
        for conn in self._connections:
            if conn["line"]:
                names.add(conn["line"])
        return sorted(names)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the station names served by ``line``, in record order."""
        return [entry["name"] for entry in self._stations if line in entry["lines"]]

    def connection_count(self) -> int:
        """Return the number of connection records."""
        return len(self._connections)

    def station_records(self) -> List[dict]:
        """Return copies of the raw station records."""
        return [{"name": s["name"], "lines": list(s["lines"])} for s in self._stations]

    def connection_records(self) -> List[dict]:
        """Return copies of the raw connection records."""
        return [dict(c) for c in self._connections]

    def get_connection(self, a: str, b: str) -> Optional[dict]:
        """Return the connection record linking ``a`` and ``b``, or None."""
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {a, b}:
                return conn
        return None

    def _entry(self, name: str) -> Optional[dict]:
        """Return the internal station record with the given name, or None."""
        for entry in self._stations:
            if entry["name"] == name:
                return entry
        return None

    # ------------------------------------------------------------------ #
    # Data updates
    # ------------------------------------------------------------------ #
    def add_line(self, line_name: str, station_names: Sequence[str],
                 distances: Sequence[float]) -> None:
        """Add a new line through an ordered sequence of stations.

        Missing stations are created; existing stations gain the new line.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            DataUpdateError: If the input is inconsistent.
        """
        line = (line_name or "").strip()
        if not line:
            raise DataUpdateError("Line name must not be empty")
        if line in self.line_names():
            raise DataUpdateError(f"Line '{line}' already exists")

        names = [str(name).strip() for name in station_names]
        if len(names) < 2:
            raise DataUpdateError("A line needs at least two stations")
        if any(not name for name in names):
            raise DataUpdateError("Station names must not be empty")
        if len(set(names)) != len(names):
            raise DataUpdateError("A line must not visit the same station twice")
        if len(distances) != len(names) - 1:
            raise DataUpdateError("Exactly one distance per consecutive station pair is required")

        cleaned_distances: List[float] = []
        for value in distances:
            distance = coerce_distance(value)
            if distance is None:
                raise DataUpdateError(f"Invalid distance {value!r}; must be a positive number")
            cleaned_distances.append(distance)

        for a, b in zip(names, names[1:]):
            if self.get_connection(a, b) is not None:
                raise DataUpdateError(f"Connection between '{a}' and '{b}' already exists")

        for name in names:
            entry = self._entry(name)
            if entry is None:
                self._stations.append({"name": name, "lines": [line]})
            elif line not in entry["lines"]:
                entry["lines"].append(line)

        for a, b, distance in zip(names, names[1:], cleaned_distances):
            self._connections.append({"source": a, "dest": b,
                                      "distance": distance, "line": line})
        self.rebuild()

    def modify_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[Sequence[str]] = None) -> None:
        """Rename a station and/or replace the lines serving it.

        Raises:
            DataUpdateError: If the station does not exist, the new name is taken
                or the new line list is empty.
        """
        entry = self._entry(name)
        if entry is None:
            raise DataUpdateError(f"Station '{name}' does not exist")

        if lines is not None:
            new_lines = _clean_lines(lines)
            if not new_lines:
                raise DataUpdateError("A station must be served by at least one line")
            entry["lines"] = new_lines

        if new_name is not None and new_name.strip() and new_name.strip() != name:
            target = new_name.strip()
            if self._entry(target) is not None:
                raise DataUpdateError(f"Station '{target}' already exists")
            entry["name"] = target
            for conn in self._connections:
                if conn["source"] == name:
                    conn["source"] = target
                if conn["dest"] == name:
                    conn["dest"] = target
        self.rebuild()

    def update_distance(self, a: str, b: str, distance: float) -> None:
        """Update the distance of the connection between two stations.

        Raises:
            DataUpdateError: If no connection exists or the distance is invalid.
        """
        value = coerce_distance(distance)
        if value is None:
            raise DataUpdateError(f"Invalid distance {distance!r}; must be a positive number")
        matches = [c for c in self._connections if {c["source"], c["dest"]} == {a, b}]
        if not matches:
            raise DataUpdateError(f"No connection exists between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = value
        self.rebuild()

    def to_dict(self) -> dict:
        """Return the network as a JSON-serializable dictionary."""
        return {
            "stations": self.station_records(),
            "connections": [
                {"source": c["source"], "dest": c["dest"],
                 "distance": _json_number(c["distance"]), "line": c["line"]}
                for c in self._connections
            ],
        }
