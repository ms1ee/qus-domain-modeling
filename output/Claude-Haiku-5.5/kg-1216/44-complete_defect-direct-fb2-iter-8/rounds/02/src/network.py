"""Subway network management.

``SubwayNetwork`` turns the raw JSON dataset into a ``Graph`` (assigning station
numbers), offers name standardisation, data integrity checks, and data update
operations (adding lines, modifying stations, updating distances).
"""
from __future__ import annotations

import copy
from typing import Any, Optional

try:
    from .data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
    from .models import Edge, Graph
except ImportError:  # imported as a top-level module with src/ on sys.path
    from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
    from models import Edge, Graph

# Representative stations expected on the main lines (used by the coverage check).
REPRESENTATIVE_STATIONS: dict[str, list[str]] = {
    "Line 1": ["Pingguoyuan", "Sihui", "Tiananmen West", "Wukesong"],
    "Line 2": ["Xizhimen", "Dongzhimen", "Jianguomen"],
    "Line 4": ["Beijing Zoo", "Xizhimen"],
    "Line 5": ["Songjiazhuang", "Dongdan"],
    "Line 6": ["Beijing West Railway Station"],
    "Line 8": ["Shichahai"],
    "Line 10": ["Guomao"],
    "Line 13": ["Xi'erqi"],
}

# Segments longer than this (meters) are reported as suspicious by the accuracy check.
MAX_REASONABLE_SEGMENT_M = 5000


class SubwayNetwork:
    """Subway network model built from the dataset dictionary.

    Attributes:
        data: Deep copy of the raw dataset (source of truth for updates).
        station_to_number: Mapping station name -> station number.
        number_to_station: Mapping station number -> station name.
        graph: The weighted undirected ``Graph``.
        lines_of: Mapping station name -> list of lines serving it.
        skipped_connections: Descriptions of connections rejected while building.
    """

    def __init__(self, data: dict[str, Any]) -> None:
        self._validate_structure(data)
        self.data: dict[str, Any] = copy.deepcopy(data)
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.graph: Graph = Graph()
        self.lines_of: dict[str, list[str]] = {}
        self.skipped_connections: list[str] = []
        self._normalized: dict[str, str] = {}
        self.build()

    # ----- construction ------------------------------------------------------
    @staticmethod
    def _validate_structure(data: Any) -> None:
        if not isinstance(data, dict):
            raise ValueError("subway data must be a dictionary")
        for key in ("stations", "connections"):
            if not isinstance(data.get(key), list):
                raise ValueError(f"subway data field '{key}' must be a list")

    @classmethod
    def from_file(cls, path: str = DATA_FILE_PATH) -> "SubwayNetwork":
        """Load the dataset from ``path`` and build the network."""
        return cls(load_subway_data(path))

    @staticmethod
    def _normalize(name: str) -> str:
        return " ".join(str(name).split()).casefold()

    def build(self) -> None:
        """(Re)build station numbers, the graph and lookup tables from ``self.data``."""
        lines_of: dict[str, list[str]] = {}
        for station in self.data["stations"]:
            if not isinstance(station, dict):
                continue
            name = str(station.get("name", "")).strip()
            if not name:
                continue
            bucket = lines_of.setdefault(name, [])
            for line in station.get("lines", []):
                if line not in bucket:
                    bucket.append(line)

        # Stations referenced only by connections are still added to the network.
        for conn in self.data["connections"]:
            if not isinstance(conn, dict):
                continue
            for key in ("source", "dest"):
                name = conn.get(key)
                if isinstance(name, str) and name:
                    lines_of.setdefault(name, [])

        self.lines_of = lines_of
        self.station_to_number = {}
        self.number_to_station = {}
        self._normalized = {}
        self.graph = Graph()

        for number, name in enumerate(lines_of):
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self._normalized[self._normalize(name)] = name
            self.graph.set_station_lines(name, lines_of[name])
            self.graph.add_vertex(number)

        self.skipped_connections = []
        for conn in self.data["connections"]:
            try:
                src = self.station_to_number[conn["source"]]
                dst = self.station_to_number[conn["dest"]]
                distance = conn["distance"]
                if isinstance(distance, bool) or not isinstance(distance, int):
                    raise ValueError("distance must be an integer number of meters")
                self.graph.add_edge(Edge(src, dst, distance, conn["line"]))
            except (KeyError, ValueError, TypeError) as exc:
                self.skipped_connections.append(f"{conn!r}: {exc}")

    # ----- lookups -----------------------------------------------------------
    def standardize_station(self, name: Any) -> Optional[str]:
        """Return the official station name matching ``name``, or None.

        Matching ignores case and extra whitespace.
        """
        if not isinstance(name, str):
            return None
        if name in self.station_to_number:
            return name
        return self._normalized.get(self._normalize(name))

    def has_station(self, name: Any) -> bool:
        """Return True if ``name`` resolves to an official station."""
        return self.standardize_station(name) is not None

    def number_of(self, name: str) -> int:
        """Return the station number of ``name``.

        Raises:
            KeyError: If the station does not exist.
        """
        std = self.standardize_station(name)
        if std is None:
            raise KeyError(f"station '{name}' does not exist")
        return self.station_to_number[std]

    def name_of(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def lines_for(self, name: str) -> list[str]:
        """Return the lines serving the station ``name``.

        Raises:
            KeyError: If the station does not exist.
        """
        std = self.standardize_station(name)
        if std is None:
            raise KeyError(f"station '{name}' does not exist")
        return list(self.lines_of[std])

    def all_stations(self) -> list[str]:
        """Return all station names in dataset order."""
        return list(self.lines_of.keys())

    def all_lines(self) -> list[str]:
        """Return all line names, sorted."""
        lines: set[str] = set()
        for ls in self.lines_of.values():
            lines.update(ls)
        return sorted(lines)

    def stations_on_line(self, line: str) -> list[str]:
        """Return the stations serving ``line`` in dataset order."""
        return [name for name, ls in self.lines_of.items() if line in ls]

    # ----- integrity checks --------------------------------------------------
    def _components(self) -> list[list[int]]:
        seen: set[int] = set()
        components: list[list[int]] = []
        for start in self.graph.vertices():
            if start in seen:
                continue
            component: list[int] = []
            stack = [start]
            seen.add(start)
            while stack:
                v = stack.pop()
                component.append(v)
                for edge in self.graph.adj(v):
                    w = edge.other(v)
                    if w not in seen:
                        seen.add(w)
                        stack.append(w)
            components.append(component)
        return components

    def check_integrity(self) -> list[str]:
        """Run data integrity checks.

        Returns:
            A list of human-readable issue descriptions; empty when the data passes.
        """
        issues: list[str] = []
        official = {
            st["name"]
            for st in self.data["stations"]
            if isinstance(st, dict) and isinstance(st.get("name"), str)
        }

        # 1. Station coverage of representative stations on main lines.
        known_lines = set(self.all_lines())
        for line, reps in REPRESENTATIVE_STATIONS.items():
            if line not in known_lines:
                issues.append(f"[coverage] main line '{line}' has no stations in the dataset")
                continue
            for rep in reps:
                if rep not in self.station_to_number:
                    issues.append(f"[coverage] representative station '{rep}' of {line} is missing")
                elif line not in self.lines_of.get(rep, []):
                    issues.append(f"[coverage] station '{rep}' is not listed on {line}")

        # 2. Connection integrity.
        for msg in self.skipped_connections:
            issues.append(f"[connection] invalid connection skipped: {msg}")

        for conn in self.data["connections"]:
            if not isinstance(conn, dict):
                issues.append(f"[connection] malformed connection entry: {conn!r}")
                continue
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            unknown = [n for n in (src, dst) if n not in official]
            for name in unknown:
                issues.append(f"[connection] connection references unknown station '{name}'")
            if unknown:
                continue
            for name in (src, dst):
                if line not in self.lines_of.get(name, []):
                    issues.append(
                        f"[connection] line '{line}' does not serve station '{name}' ({src} - {dst})"
                    )

        for name in self.lines_of:
            if name in official and not self.graph.adj(self.station_to_number[name]):
                issues.append(f"[connection] station '{name}' has no connections")

        components = self._components()
        if len(components) > 1:
            issues.append(f"[connection] network is split into {len(components)} disconnected components")

        # 3. Distance accuracy.
        seen_pairs: dict[tuple, Any] = {}
        for conn in self.data["connections"]:
            if not isinstance(conn, dict):
                continue
            distance = conn.get("distance")
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            if isinstance(distance, int) and not isinstance(distance, bool):
                if distance > MAX_REASONABLE_SEGMENT_M:
                    issues.append(
                        f"[accuracy] distance {distance} m between {src} and {dst} looks unusually large"
                    )
            key = (frozenset((src, dst)), line)
            if key in seen_pairs and seen_pairs[key] != distance:
                issues.append(
                    f"[accuracy] conflicting distances for {src} - {dst} on {line}: "
                    f"{seen_pairs[key]} m vs {distance} m"
                )
            seen_pairs.setdefault(key, distance)

        return issues

    # ----- data updates ------------------------------------------------------
    def add_line(self, line: str, stations: list[str], distances: list[int]) -> None:
        """Add a new line made of consecutive ``stations`` joined by ``distances``.

        Existing stations are reused (and gain the new line); unknown ones are created.

        Raises:
            ValueError: On invalid or conflicting input.
        """
        if not isinstance(line, str) or not line.strip():
            raise ValueError("line name must be a non-empty string")
        line = line.strip()
        if line in self.all_lines():
            raise ValueError(f"line '{line}' already exists")
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("distances must contain exactly one value per adjacent station pair")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, int) or d <= 0:
                raise ValueError("distances must be positive integers (meters)")

        resolved = [self.standardize_station(s) or str(s).strip() for s in stations]
        if len(set(resolved)) != len(resolved):
            raise ValueError("a line cannot contain the same station twice")

        by_name = {st["name"]: st for st in self.data["stations"] if isinstance(st, dict) and "name" in st}
        for name in resolved:
            if name in by_name:
                entry = by_name[name]
                entry.setdefault("lines", [])
                if line not in entry["lines"]:
                    entry["lines"].append(line)
            else:
                entry = {"name": name, "lines": [line]}
                self.data["stations"].append(entry)
                by_name[name] = entry

        for i, d in enumerate(distances):
            self.data["connections"].append(
                {"source": resolved[i], "dest": resolved[i + 1], "distance": d, "line": line}
            )
        self.build()

    def modify_station(self, name: str, new_name: Optional[str] = None, lines: Optional[list[str]] = None) -> None:
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is empty or already in use.
        """
        std = self.standardize_station(name)
        if std is None:
            raise KeyError(f"station '{name}' does not exist")

        entries = [st for st in self.data["stations"] if isinstance(st, dict) and st.get("name") == std]
        if not entries:
            entries = [{"name": std, "lines": []}]
            self.data["stations"].append(entries[0])

        if new_name is not None and new_name != std:
            new_name = str(new_name).strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if self.standardize_station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            for st in entries:
                st["name"] = new_name
            for conn in self.data["connections"]:
                if isinstance(conn, dict):
                    if conn.get("source") == std:
                        conn["source"] = new_name
                    if conn.get("dest") == std:
                        conn["dest"] = new_name

        if lines is not None:
            for st in entries:
                st["lines"] = list(lines)
        self.build()

    def update_distance(self, source: str, dest: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance of every connection between two stations.

        Returns:
            The number of connections updated.

        Raises:
            KeyError: If a station or the connection does not exist.
            ValueError: If the distance is not a positive integer.
        """
        s = self.standardize_station(source)
        d = self.standardize_station(dest)
        if s is None or d is None:
            raise KeyError("both stations must exist to update a distance")
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")

        matched = 0
        for conn in self.data["connections"]:
            if not isinstance(conn, dict):
                continue
            pair = {conn.get("source"), conn.get("dest")}
            if pair == {s, d} and (line is None or conn.get("line") == line):
                conn["distance"] = distance
                matched += 1
        if matched == 0:
            raise KeyError(f"no connection found between '{source}' and '{dest}'")
        self.build()
        return matched

    def apply_operations(self, operations: list[dict[str, Any]]) -> list[str]:
        """Apply a list of update operations in order.

        Supported operations:
            {"op": "add_line", "line": str, "stations": [str], "distances": [int]}
            {"op": "modify_station", "name": str, "new_name": str?, "lines": [str]?}
            {"op": "update_distance", "source": str, "dest": str, "distance": int, "line": str?}

        Returns:
            Human-readable messages describing each applied operation.

        Raises:
            ValueError: If an operation is malformed or fails (message names the index).
        """
        messages: list[str] = []
        for index, op in enumerate(operations, 1):
            if not isinstance(op, dict):
                raise ValueError(f"operation #{index} must be an object")
            kind = op.get("op")
            try:
                if kind == "add_line":
                    self.add_line(op["line"], op["stations"], op["distances"])
                    messages.append(f"Added line '{op['line']}' with {len(op['stations'])} stations")
                elif kind == "modify_station":
                    self.modify_station(op["name"], op.get("new_name"), op.get("lines"))
                    messages.append(f"Modified station '{op['name']}'")
                elif kind == "update_distance":
                    n = self.update_distance(op["source"], op["dest"], op["distance"], op.get("line"))
                    messages.append(
                        f"Updated distance between '{op['source']}' and '{op['dest']}' ({n} connection(s))"
                    )
                else:
                    raise ValueError(f"unknown operation '{kind}'")
            except (KeyError, ValueError) as exc:
                raise ValueError(f"operation #{index} failed: {exc}") from exc
        return messages

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the current dataset to ``path``."""
        save_subway_data(self.data, path)
