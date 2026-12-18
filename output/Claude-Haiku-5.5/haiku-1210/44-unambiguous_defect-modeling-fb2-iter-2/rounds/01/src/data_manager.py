"""Management of the Beijing Subway network data.

``DataManager`` loads the dataset, derives line station sequences, builds the
``Graph`` used by path planning, performs integrity checks and supports
in-memory updates (adding lines, renaming/modifying stations, updating
distances) followed by a graph rebuild.
"""

import json
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be represented in the dataset.
MAIN_LINES: Tuple[str, ...] = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

# Distances above this value (meters) are reported as suspicious.
MAX_REASONABLE_DISTANCE_M = 5000


class DataManager:
    """Owns the subway network data and the derived graph.

    Attributes:
        data_source: path the data was loaded from.
        declared_stations: names listed explicitly in the ``stations`` section.
        station_lines: station name -> list of line names.
        connections: list of dicts with keys source, dest, distance, line.
        lines: line name -> ordered list of station names (derived).
        graph: the ``Graph`` built from the data.
        station_to_number / number_to_station: station name/number mappings.
        last_check_result: text of the most recent integrity check.
    """

    def __init__(self, data: Optional[Dict[str, Any]] = None, data_source: str = DATA_FILE_PATH) -> None:
        self.data_source = data_source
        raw = data if data is not None else load_subway_data(data_source)
        if not isinstance(raw, dict):
            raise ValueError("subway data must be a JSON object")
        self.declared_stations: Set[str] = set()
        self.station_lines: Dict[str, List[str]] = {}
        self.connections: List[Dict[str, Any]] = []
        self.lines: Dict[str, List[str]] = {}
        self.graph: Optional[Graph] = None
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.last_check_result: str = ""
        self.last_check_ok: bool = True
        self._ingest(raw)
        self.rebuild()

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def _ingest(self, raw: Dict[str, Any]) -> None:
        """Copy the raw dataset into the manager's internal structures."""
        for station in raw.get("stations", []):
            name = str(station["name"]).strip()
            self.declared_stations.add(name)
            current = self.station_lines.setdefault(name, [])
            for line in station.get("lines", []):
                line_name = str(line).strip()
                if line_name and line_name not in current:
                    current.append(line_name)

        for conn in raw.get("connections", []):
            src = str(conn["source"]).strip()
            dst = str(conn["dest"]).strip()
            line = str(conn["line"]).strip()
            distance = int(round(float(conn["distance"])))
            self.connections.append({"source": src, "dest": dst, "distance": distance, "line": line})
            # Endpoints missing from the station section are still kept so the
            # graph is complete; the integrity check reports them.
            self.station_lines.setdefault(src, [])
            self.station_lines.setdefault(dst, [])

    def rebuild(self) -> None:
        """Rebuild the graph, station mappings and line sequences from current data."""
        graph = Graph()
        mapping: Dict[str, int] = {}
        for number, name in enumerate(sorted(self.station_lines), start=1):
            graph.register_station(name, number)
            graph.set_station_lines(name, self.station_lines[name])
            mapping[name] = number

        for conn in self.connections:
            if conn["source"] == conn["dest"] or conn["distance"] < 0:
                continue  # invalid entries are reported by check_integrity
            graph.add_edge(
                Edge(mapping[conn["source"]], mapping[conn["dest"]], conn["distance"], conn["line"])
            )

        self.graph = graph
        self.station_to_number = dict(graph.station_to_number)
        self.number_to_station = dict(graph.number_to_station)
        self.lines = self._derive_line_sequences()

    def _derive_line_sequences(self) -> Dict[str, List[str]]:
        """Derive the ordered station sequence of every line.

        Each line's connections form a path or a set of paths; the walk starts
        from degree-one endpoints so stations come out in travel order.
        Declared stations that have no connection are appended at the end.
        """
        adjacency: Dict[str, Dict[str, List[str]]] = {}
        for conn in self.connections:
            adj = adjacency.setdefault(conn["line"], {})
            adj.setdefault(conn["source"], []).append(conn["dest"])
            adj.setdefault(conn["dest"], []).append(conn["source"])

        result: Dict[str, List[str]] = {}
        for line, adj in adjacency.items():
            ordered: List[str] = []
            visited: Set[str] = set()
            starts = sorted(s for s, nbrs in adj.items() if len(nbrs) == 1) or sorted(adj)
            for start in starts:
                if start in visited:
                    continue
                current: Optional[str] = start
                previous: Optional[str] = None
                while current is not None and current not in visited:
                    visited.add(current)
                    ordered.append(current)
                    candidates = [n for n in adj[current] if n != previous and n not in visited]
                    previous, current = current, (candidates[0] if candidates else None)
            result[line] = ordered

        for name in sorted(self.station_lines):
            for line in self.station_lines[name]:
                seq = result.setdefault(line, [])
                if name not in seq:
                    seq.append(name)
        return result

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def resolve_station(self, name: Optional[str]) -> Optional[str]:
        """Map user input to an official station name.

        Surrounding whitespace is ignored, a trailing "站" is optional, and
        matching is case-insensitive. Returns ``None`` if no station matches.
        """
        if not name:
            return None
        text = name.strip()
        candidates = [text]
        if text.endswith("站") and len(text) > 1:
            candidates.append(text[:-1].strip())
        for candidate in candidates:
            if candidate in self.station_lines:
                return candidate
        folded = {station.casefold(): station for station in self.station_lines}
        for candidate in candidates:
            match = folded.get(candidate.casefold())
            if match is not None:
                return match
        return None

    def station_exists(self, name: str) -> bool:
        return self.resolve_station(name) is not None

    def get_station_lines(self, name: str) -> List[str]:
        return list(self.station_lines.get(name, []))

    def station_names(self) -> List[str]:
        return sorted(self.station_lines)

    def line_names(self) -> List[str]:
        return sorted(self.lines)

    def _require_station(self, name: str) -> str:
        resolved = self.resolve_station(name)
        if resolved is None:
            raise ValueError(f"Station '{name}' does not exist")
        return resolved

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------
    def add_line(self, name: str, stations: List[str], distances: List[int]) -> None:
        """Add a new line given its ordered stations and consecutive distances.

        Args:
            name: new line name (must be unused).
            stations: ordered station names (at least two).
            distances: positive distances in meters between consecutive stations.

        Raises:
            ValueError: on invalid or duplicate input.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("line name must not be empty")
        if name in self.lines:
            raise ValueError(f"line '{name}' already exists")
        names = [str(s).strip() for s in stations]
        if len(names) < 2 or any(not n for n in names):
            raise ValueError("a line needs at least two named stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("expected one distance per pair of consecutive stations")
        values = []
        for d in distances:
            value = int(round(float(d)))
            if value <= 0:
                raise ValueError("distances must be positive")
            values.append(value)

        for station in names:
            self.station_lines.setdefault(station, [])
            if name not in self.station_lines[station]:
                self.station_lines[station].append(name)
        for (a, b), value in zip(zip(names, names[1:]), values):
            self.connections.append({"source": a, "dest": b, "distance": value, "line": name})
        self.rebuild()

    def update_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[List[str]] = None) -> None:
        """Rename a station and/or replace its list of lines.

        Raises:
            ValueError: if the station does not exist or the new name is taken.
        """
        old = self._require_station(name)
        target = (new_name or old).strip()
        if not target:
            raise ValueError("station name must not be empty")
        if target != old and target in self.station_lines:
            raise ValueError(f"station '{target}' already exists")
        if lines is None:
            new_lines = list(self.station_lines[old])
        else:
            new_lines = []
            for line in lines:
                line_name = str(line).strip()
                if line_name and line_name not in new_lines:
                    new_lines.append(line_name)

        if target != old:
            del self.station_lines[old]
            if old in self.declared_stations:
                self.declared_stations.discard(old)
                self.declared_stations.add(target)
            for conn in self.connections:
                if conn["source"] == old:
                    conn["source"] = target
                if conn["dest"] == old:
                    conn["dest"] = target
        self.station_lines[target] = new_lines
        self.rebuild()

    def update_distance(self, a: str, b: str, distance: int, line: Optional[str] = None) -> int:
        """Update the distance of the connection(s) between two stations.

        Args:
            a, b: station names (any order).
            distance: new positive distance in meters.
            line: restrict the update to connections on this line.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: if the distance is invalid or no connection matches.
        """
        first = self._require_station(a)
        second = self._require_station(b)
        value = int(round(float(distance)))
        if value <= 0:
            raise ValueError("distance must be positive")
        matches = [
            conn for conn in self.connections
            if {conn["source"], conn["dest"]} == {first, second}
            and (line is None or conn["line"] == line)
        ]
        if not matches:
            raise ValueError(f"no connection between '{first}' and '{second}'")
        for conn in matches:
            conn["distance"] = value
        self.rebuild()
        return len(matches)

    def save_data(self, path: Optional[str] = None) -> str:
        """Write the current dataset to a JSON file and return the path used."""
        target = path or self.data_source
        payload = {
            "stations": [
                {"name": name, "lines": list(self.station_lines[name])}
                for name in sorted(self.station_lines)
            ],
            "connections": [dict(conn) for conn in self.connections],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return target

    # ------------------------------------------------------------------
    # Integrity check
    # ------------------------------------------------------------------
    def check_integrity(self) -> Tuple[bool, str]:
        """Run the data integrity checks.

        Checks performed:
        * coverage of the main lines;
        * connection integrity (declared endpoints, line membership, duplicates,
          self-loops, network connectivity);
        * distance accuracy (positive, plausible values).

        Returns:
            ``(ok, report_text)`` where ``ok`` is False if any error was found.
        """
        errors: List[str] = []
        warnings: List[str] = []

        # Station coverage of main lines.
        for line in MAIN_LINES:
            if not self.lines.get(line):
                warnings.append(f"Main line '{line}' has no stations in the dataset")

        connected_on: Set[Tuple[str, str]] = set()
        seen_keys: Set[Tuple[str, str, str]] = set()
        adjacency: Dict[str, Set[str]] = {}

        for conn in self.connections:
            src, dst, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
            label = f"{src} - {dst} ({line})"
            if src == dst:
                errors.append(f"Self-loop connection at '{src}' on '{line}'")
            for name in (src, dst):
                if name not in self.declared_stations:
                    errors.append(f"Connection {label} references undeclared station '{name}'")
                elif line not in self.station_lines.get(name, []):
                    errors.append(f"Station '{name}' is not listed on line '{line}' (connection {label})")
                connected_on.add((name, line))
            key = (min(src, dst), max(src, dst), line)
            if key in seen_keys:
                warnings.append(f"Duplicate connection {label}")
            seen_keys.add(key)
            if dist <= 0:
                errors.append(f"Non-positive distance {dist} m for connection {label}")
            elif dist > MAX_REASONABLE_DISTANCE_M:
                warnings.append(f"Unusually long distance {dist} m for connection {label}")
            adjacency.setdefault(src, set()).add(dst)
            adjacency.setdefault(dst, set()).add(src)

        for name in sorted(self.declared_stations):
            lines_of_station = self.station_lines.get(name, [])
            if not lines_of_station:
                warnings.append(f"Station '{name}' is not assigned to any line")
            for line in lines_of_station:
                if (name, line) not in connected_on:
                    warnings.append(f"Station '{name}' is listed on '{line}' but has no connection on it")

        # Connectivity of the whole network.
        nodes = set(adjacency)
        components = 0
        visited: Set[str] = set()
        for start in sorted(nodes):
            if start in visited:
                continue
            components += 1
            queue = deque([start])
            visited.add(start)
            while queue:
                current = queue.popleft()
                for nxt in adjacency.get(current, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
        if components > 1:
            warnings.append(f"Network is split into {components} disconnected components")

        ok = not errors
        lines_out = [
            "Beijing Subway data integrity check",
            f"Stations: {len(self.station_lines)}, connections: {len(self.connections)}, "
            f"lines: {len(self.lines)}",
            f"Errors: {len(errors)}, warnings: {len(warnings)}",
        ]
        for message in errors:
            lines_out.append(f"  [ERROR] {message}")
        for message in warnings:
            lines_out.append(f"  [WARN]  {message}")
        lines_out.append("Result: PASSED" if ok else "Result: FAILED")
        text = "\n".join(lines_out)
        self.last_check_result = text
        self.last_check_ok = ok
        return ok, text
