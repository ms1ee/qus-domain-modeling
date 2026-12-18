"""Data management: loading, integrity checks, graph construction and data updates."""

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def is_ok(self) -> bool:
        """True if no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self) -> str:
        """Return a human-readable summary of the report."""
        status = "PASSED" if self.is_ok else "FAILED"
        lines = [f"Data integrity check: {status}",
                 f"Errors: {len(self.errors)}, warnings: {len(self.warnings)}"]
        for item in self.errors:
            lines.append(f"  [ERROR] {item}")
        for item in self.warnings:
            lines.append(f"  [WARNING] {item}")
        return "\n".join(lines)


class DataManager:
    """Manages the Beijing Subway network data read from a JSON file.

    The in-memory data can be updated (new lines, station edits, distance updates)
    and saved back to disk. Graphs are rebuilt on demand with build_graph().
    """

    # Main lines that the data set is expected to cover (PRD section 4.1).
    REQUIRED_MAIN_LINES = (
        "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
        "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
        "Fangshan Line", "Airport Line",
    )
    # Plausible range of inter-station distances in meters (used for accuracy warnings).
    MIN_DISTANCE_M = 50
    MAX_DISTANCE_M = 10000

    def __init__(self, source_file: str = DATA_FILE_PATH) -> None:
        self.source_file = source_file
        self.last_updated: Optional[str] = None
        self._stations: List[Dict] = []
        self._connections: List[Dict] = []
        self._loaded = False

    # ------------------------------------------------------------------ loading
    def load(self) -> "DataManager":
        """Load the data file into memory and return self."""
        data = load_subway_data(self.source_file)
        self._stations = [{"name": s["name"], "lines": list(s["lines"])} for s in data["stations"]]
        self._connections = [
            {"source": c["source"], "dest": c["dest"],
             "distance": c["distance"], "line": c["line"]}
            for c in data["connections"]
        ]
        self._loaded = True
        self.last_updated = datetime.fromtimestamp(
            os.path.getmtime(self.source_file)).isoformat(timespec="seconds")
        return self

    def _ensure(self) -> None:
        """Load the data lazily if it has not been loaded yet."""
        if not self._loaded:
            self.load()

    def _touch(self) -> None:
        """Record the time of the last modification."""
        self.last_updated = datetime.now().isoformat(timespec="seconds")

    def _find_station(self, name: str) -> Optional[Dict]:
        """Return the station entry with the given name, or None."""
        for entry in self._stations:
            if entry["name"] == name:
                return entry
        return None

    # ------------------------------------------------------------------ queries
    def _effective_lines(self) -> Dict[str, List[str]]:
        """Map each station name to its lines, merging station entries and connections."""
        self._ensure()
        lines_map: Dict[str, List[str]] = {}
        for st in self._stations:
            lst = lines_map.setdefault(st["name"], [])
            for line in st["lines"]:
                if line not in lst:
                    lst.append(line)
        for conn in self._connections:
            for end in (conn["source"], conn["dest"]):
                lst = lines_map.setdefault(end, [])
                if conn["line"] not in lst:
                    lst.append(conn["line"])
        return lines_map

    def station_names(self) -> List[str]:
        """Return all station names, sorted."""
        return sorted(self._effective_lines())

    def get_station_lines(self, name: str) -> List[str]:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self._effective_lines().get(name, []))

    def line_names(self) -> List[str]:
        """Return all line names, sorted."""
        names = set()
        for lines in self._effective_lines().values():
            names.update(lines)
        return sorted(names)

    def line_station_names(self, line: str) -> List[str]:
        """Return the sorted names of stations served by the given line."""
        return sorted(name for name, lines in self._effective_lines().items() if line in lines)

    def get_connections(self) -> List[Dict]:
        """Return a copy of all connection records."""
        self._ensure()
        return [dict(c) for c in self._connections]

    # ------------------------------------------------------------------ graph
    def build_graph(self) -> Graph:
        """Build the weighted graph. Station numbers are assigned here, in name order."""
        lines_map = self._effective_lines()
        graph = Graph()
        for number, name in enumerate(sorted(lines_map)):
            graph.register_station(name, number)
            graph.set_station_lines(name, lines_map[name])
        for conn in self._connections:
            src = graph.station_number(conn["source"])
            dst = graph.station_number(conn["dest"])
            graph.add_edge(Edge(src, dst, conn["distance"], conn["line"]))
        return graph

    # ------------------------------------------------------------------ integrity
    def check_integrity(self) -> IntegrityReport:
        """Check station coverage, connection consistency, distance accuracy and connectivity."""
        self._ensure()
        report = IntegrityReport()

        # Station data: duplicates and declared lines.
        served: Dict[str, List[str]] = {}
        for st in self._stations:
            name = st["name"]
            if name in served:
                report.errors.append(f"duplicate station entry '{name}'")
                continue
            served[name] = list(st["lines"])
            if not st["lines"]:
                report.warnings.append(f"station '{name}' has no lines")

        # Coverage of main lines.
        present_lines = set()
        for lines in served.values():
            present_lines.update(lines)
        for conn in self._connections:
            present_lines.add(conn["line"])
        for required in self.REQUIRED_MAIN_LINES:
            if required not in present_lines:
                report.warnings.append(f"main line '{required}' is not represented in the data")

        # Connections: endpoints, line consistency, distances, duplicates.
        adjacency: Dict[str, set] = {}
        seen_pairs = set()
        for idx, conn in enumerate(self._connections):
            src, dst, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
            tag = f"connection #{idx} ({src} - {dst}, {line})"
            if src not in served:
                report.errors.append(f"{tag}: source station '{src}' is not in the station list")
            if dst not in served:
                report.errors.append(f"{tag}: destination station '{dst}' is not in the station list")
            if src == dst:
                report.errors.append(f"{tag}: connection links a station to itself")
            for end in (src, dst):
                if end in served and line not in served[end]:
                    report.errors.append(f"{tag}: station '{end}' is not served by line '{line}'")
            if not isinstance(dist, (int, float)) or isinstance(dist, bool) or dist <= 0:
                report.errors.append(f"{tag}: distance must be a positive number, got {dist}")
            elif dist < self.MIN_DISTANCE_M or dist > self.MAX_DISTANCE_M:
                report.warnings.append(
                    f"{tag}: distance {dist} m is outside the plausible range "
                    f"[{self.MIN_DISTANCE_M}, {self.MAX_DISTANCE_M}] m")
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                report.warnings.append(f"{tag}: duplicate connection")
            seen_pairs.add(key)
            adjacency.setdefault(src, set()).add(dst)
            adjacency.setdefault(dst, set()).add(src)

        # Connectivity: every station must be reachable from the first station.
        names = list(served)
        for name in names:
            if name not in adjacency:
                report.warnings.append(f"station '{name}' has no connections")
        if names:
            visited = {names[0]}
            stack = [names[0]]
            while stack:
                current = stack.pop()
                for nxt in adjacency.get(current, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
            for name in names:
                if name not in visited:
                    report.errors.append(f"station '{name}' is not connected to the network")
        return report

    # ------------------------------------------------------------------ updates
    def add_line(self, line_name: str, station_names: List[str], distances: List[int]) -> None:
        """Add a new line with an ordered station sequence and consecutive distances (meters)."""
        self._ensure()
        if not isinstance(line_name, str) or not line_name.strip():
            raise ValueError("line name must be a non-empty string")
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station sequence contains duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("expected one distance per consecutive station pair")
        for dist in distances:
            if not isinstance(dist, int) or isinstance(dist, bool) or dist <= 0:
                raise ValueError(f"distance must be a positive integer, got {dist}")

        for name in station_names:
            entry = self._find_station(name)
            if entry is None:
                self._stations.append({"name": name, "lines": [line_name]})
            elif line_name not in entry["lines"]:
                entry["lines"].append(line_name)
        for a, b, dist in zip(station_names, station_names[1:], distances):
            self._connections.append({"source": a, "dest": b, "distance": int(dist), "line": line_name})
        self._touch()

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       lines: Optional[List[str]] = None) -> None:
        """Rename a station and/or replace its lines, keeping connections consistent."""
        self._ensure()
        if old_name not in self._effective_lines():
            raise KeyError(f"station '{old_name}' does not exist")
        target_name = old_name
        if new_name and new_name != old_name:
            if new_name in self._effective_lines():
                raise ValueError(f"station '{new_name}' already exists")
            target_name = new_name
            for conn in self._connections:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name
            for entry in self._stations:
                if entry["name"] == old_name:
                    entry["name"] = new_name
        if lines is not None:
            entry = self._find_station(target_name)
            if entry is None:
                self._stations.append({"name": target_name, "lines": list(lines)})
            else:
                entry["lines"] = list(lines)
        self._touch()

    def update_distance(self, source: str, dest: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance of the connection(s) between two stations. Returns the count updated."""
        self._ensure()
        if not isinstance(distance, int) or isinstance(distance, bool) or distance <= 0:
            raise ValueError(f"distance must be a positive integer, got {distance}")
        updated = 0
        for conn in self._connections:
            same_pair = {conn["source"], conn["dest"]} == {source, dest}
            if same_pair and (line is None or conn["line"] == line):
                conn["distance"] = int(distance)
                updated += 1
        if updated == 0:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        self._touch()
        return updated

    def save(self, path: Optional[str] = None) -> str:
        """Write the current data to a JSON file (defaults to the source file). Returns the path."""
        self._ensure()
        target = path or self.source_file
        payload = {"stations": self._stations, "connections": self._connections}
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return target
