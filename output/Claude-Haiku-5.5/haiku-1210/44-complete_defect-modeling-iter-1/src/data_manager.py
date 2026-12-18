"""Data management for the Beijing Subway network.

The ``DataManager`` owns the in-memory representation of the network. It loads
``subway_data.json``, assigns station numbers, builds the weighted graph, offers
name standardization, supports data updates and runs integrity checks.
"""
from __future__ import annotations

from collections import deque

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from models import Edge, Graph

REQUIRED_MAIN_LINES: tuple[str, ...] = (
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
MIN_REASONABLE_DISTANCE_M: int = 50
MAX_REASONABLE_DISTANCE_M: int = 8000
STATION_SUFFIX: str = "站"


def _normalize(text: str) -> str:
    """Normalize a name for case- and whitespace-insensitive comparison."""
    return " ".join(text.strip().casefold().split())


class DataManager:
    """Loads and manages subway network data and the derived graph."""

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path: str = data_source_path
        self._stations: list[str] = []
        self._station_lines: dict[str, list[str]] = {}
        self._connections: list[dict] = []
        self._load_warnings: list[str] = []
        self._lookup: dict[str, str] = {}
        self.station_to_number: dict[str, int] = {}
        self.number_to_station: dict[int, str] = {}
        self.graph: Graph = Graph()
        self.load()

    # ----- loading -----------------------------------------------------------
    def load(self) -> None:
        """(Re)load the network from the data source.

        Raises:
            DataLoadError: If the file is missing or its structure is invalid.
        """
        raw = load_subway_data(self.data_source_path)
        stations_raw = raw.get("stations")
        connections_raw = raw.get("connections")
        if not isinstance(stations_raw, list) or not isinstance(connections_raw, list):
            raise DataLoadError("Data file must contain 'stations' and 'connections' lists")

        self._stations = []
        self._station_lines = {}
        self._connections = []
        self._load_warnings = []

        for entry in stations_raw:
            if not isinstance(entry, dict):
                self._load_warnings.append(f"Ignored malformed station entry: {entry!r}")
                continue
            name = str(entry.get("name", "")).strip()
            if not name:
                self._load_warnings.append("Ignored station entry without a name")
                continue
            self._add_station_name(name)
            for line in entry.get("lines") or []:
                self._attach_line(name, str(line).strip())

        for entry in connections_raw:
            try:
                source = str(entry["source"]).strip()
                dest = str(entry["dest"]).strip()
                distance = int(round(float(entry["distance"])))
                line = str(entry["line"]).strip()
            except (KeyError, TypeError, ValueError) as exc:
                raise DataLoadError(f"Malformed connection entry {entry!r}: {exc}") from exc
            self._connections.append(
                {"source": source, "dest": dest, "distance": distance, "line": line}
            )
            for name in (source, dest):
                if name not in self._station_lines:
                    self._add_station_name(name)
                    self._attach_line(name, line)
                    self._load_warnings.append(
                        f"Station '{name}' appears in connections but not in the station list"
                    )

        self._rebuild()

    def _add_station_name(self, name: str) -> None:
        if name not in self._station_lines:
            self._station_lines[name] = []
            self._stations.append(name)

    def _attach_line(self, name: str, line: str) -> None:
        if line and line not in self._station_lines[name]:
            self._station_lines[name].append(line)

    def _rebuild(self) -> None:
        """Recreate station numbers, the graph and the name lookup table."""
        self.station_to_number = {}
        self.number_to_station = {}
        self._lookup = {}
        self.graph = Graph()

        for number, name in enumerate(self._stations):
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self._lookup[_normalize(name)] = name
            self.graph.set_station_lines(name, self._station_lines[name])
            self.graph.add_vertex(number)

        for conn in self._connections:
            if conn["distance"] < 0:
                continue  # reported by check_integrity
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

    # ----- queries -----------------------------------------------------------
    def station_names(self) -> list[str]:
        """Return all official station names."""
        return list(self._stations)

    def line_names(self) -> list[str]:
        """Return all known line names in sorted order."""
        lines = set()
        for station_lines in self._station_lines.values():
            lines.update(station_lines)
        for conn in self._connections:
            lines.add(conn["line"])
        return sorted(line for line in lines if line)

    def get_station_lines(self, name: str) -> list[str]:
        """Return the lines serving a station."""
        official = self._require_station(name)
        return list(self._station_lines[official])

    def stations_on_line(self, line: str) -> list[str]:
        """Return the names of stations served by ``line``."""
        return [name for name in self._stations if line in self._station_lines[name]]

    def standardize_station_name(self, name) -> str | None:
        """Map user input to an official station name, or None if unknown."""
        if name is None:
            return None
        stripped = " ".join(str(name).split())
        if not stripped:
            return None
        if stripped in self.station_to_number:
            return stripped
        key = _normalize(stripped)
        if key in self._lookup:
            return self._lookup[key]
        if stripped.endswith(STATION_SUFFIX):
            key = _normalize(stripped[: -len(STATION_SUFFIX)])
            if key in self._lookup:
                return self._lookup[key]
        return None

    # ----- updates -----------------------------------------------------------
    def add_line(self, line_name: str, station_names: list[str], distances: list[int]) -> None:
        """Add a new line described by an ordered station list and segment distances.

        Raises:
            ValueError: If the line already exists or the input is inconsistent.
        """
        line = line_name.strip()
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.line_names():
            raise ValueError(f"Line '{line}' already exists")
        names = [name.strip() for name in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not name for name in names):
            raise ValueError("Station names must not be empty")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than the number of stations")
        clean_distances = []
        for value in distances:
            distance = int(value)
            if distance <= 0:
                raise ValueError("Distances must be positive")
            clean_distances.append(distance)

        for name in names:
            self._add_station_name(name)
            self._attach_line(name, line)
        for index, distance in enumerate(clean_distances):
            self._connections.append(
                {"source": names[index], "dest": names[index + 1], "distance": distance, "line": line}
            )
        self._rebuild()

    def modify_station(self, name: str, lines: list[str] | None = None, new_name: str | None = None) -> None:
        """Replace a station's lines and/or rename it.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used by another station.
        """
        official = self._require_station(name)
        if lines is not None:
            cleaned: list[str] = []
            for line in lines:
                text = str(line).strip()
                if text and text not in cleaned:
                    cleaned.append(text)
            self._station_lines[official] = cleaned
        if new_name is not None and new_name.strip() and new_name.strip() != official:
            target = " ".join(new_name.split())
            if target in self._station_lines:
                raise ValueError(f"Station '{target}' already exists")
            self._stations = [target if s == official else s for s in self._stations]
            self._station_lines[target] = self._station_lines.pop(official)
            for conn in self._connections:
                if conn["source"] == official:
                    conn["source"] = target
                if conn["dest"] == official:
                    conn["dest"] = target
        self._rebuild()

    def update_distance(self, source: str, dest: str, distance: int) -> int:
        """Update the distance of every connection between two stations.

        Returns:
            The number of connections updated.

        Raises:
            KeyError: If a station does not exist or no connection links them.
            ValueError: If the distance is not positive.
        """
        a = self._require_station(source)
        b = self._require_station(dest)
        value = int(distance)
        if value <= 0:
            raise ValueError("Distance must be positive")
        matched = 0
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {a, b}:
                conn["distance"] = value
                matched += 1
        if matched == 0:
            raise KeyError(f"No connection between '{a}' and '{b}'")
        self._rebuild()
        return matched

    def _require_station(self, name: str) -> str:
        official = self.standardize_station_name(name)
        if official is None:
            raise KeyError(f"Station '{name}' does not exist")
        return official

    # ----- integrity ---------------------------------------------------------
    def check_integrity(self) -> tuple[list[str], list[str]]:
        """Run data integrity checks.

        Returns:
            A tuple ``(errors, warnings)`` of human-readable messages.
        """
        errors: list[str] = []
        warnings: list[str] = list(self._load_warnings)

        if not self._stations:
            errors.append("No stations are defined")

        # Coverage of representative main lines.
        available_lines = set(self.line_names())
        for line in REQUIRED_MAIN_LINES:
            if line not in available_lines:
                warnings.append(f"Main line '{line}' is not covered by the data")
            elif len(self.stations_on_line(line)) < 2:
                warnings.append(f"Main line '{line}' has fewer than two stations")

        # Connection relationships and distance accuracy.
        seen: set = set()
        for conn in self._connections:
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            distance = conn["distance"]
            label = f"{source} -> {dest} ({line})"
            if source == dest:
                errors.append(f"Self-loop connection at '{source}' on line '{line}'")
            if distance <= 0:
                errors.append(f"Non-positive distance {distance} m for connection {label}")
            elif not (MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M):
                warnings.append(f"Distance {distance} m for connection {label} is outside the usual range")
            for name in (source, dest):
                if name not in self._station_lines:
                    errors.append(f"Connection {label} references unknown station '{name}'")
                elif line not in self._station_lines[name]:
                    errors.append(
                        f"Connection {label}: line '{line}' is not listed for station '{name}'"
                    )
            key = (frozenset((source, dest)), line)
            if key in seen:
                warnings.append(f"Duplicate connection {label}")
            seen.add(key)

        # Stations without connections.
        connected_names = set()
        for conn in self._connections:
            connected_names.add(conn["source"])
            connected_names.add(conn["dest"])
        for name in self._stations:
            if name not in connected_names:
                warnings.append(f"Station '{name}' has no connections")

        # Each line should form one continuous segment.
        for line in self.line_names():
            adjacency: dict[str, set[str]] = {}
            for conn in self._connections:
                if conn["line"] != line:
                    continue
                adjacency.setdefault(conn["source"], set()).add(conn["dest"])
                adjacency.setdefault(conn["dest"], set()).add(conn["source"])
            if adjacency and _count_components_by_name(adjacency) > 1:
                errors.append(f"Line '{line}' is split into disconnected segments in the data")

        # Whole network connectivity.
        components = _count_graph_components(self.graph)
        if components > 1:
            errors.append(f"Network is split into {components} disconnected components")

        return errors, warnings


def _count_components_by_name(adjacency: dict[str, set[str]]) -> int:
    """Count connected components of a name-keyed adjacency mapping."""
    visited: set[str] = set()
    count = 0
    for start in adjacency:
        if start in visited:
            continue
        count += 1
        queue = deque([start])
        visited.add(start)
        while queue:
            node = queue.popleft()
            for neighbour in adjacency.get(node, ()):
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
    return count


def _count_graph_components(graph: Graph) -> int:
    """Count connected components of the station graph."""
    visited: set[int] = set()
    count = 0
    for start in graph.vertices():
        if start in visited:
            continue
        count += 1
        queue = deque([start])
        visited.add(start)
        while queue:
            node = queue.popleft()
            for edge in graph.adjacent(node):
                if edge.dest not in visited:
                    visited.add(edge.dest)
                    queue.append(edge.dest)
    return count
