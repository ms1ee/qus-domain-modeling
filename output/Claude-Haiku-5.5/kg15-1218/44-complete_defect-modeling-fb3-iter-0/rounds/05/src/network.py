"""
Subway network management: station registry, line registry, graph construction,
data update operations and integrity checks.
"""

import json
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

try:
    from .models import Edge, Graph, Line, Station
except ImportError:  # executed when the file is run outside a package
    from models import Edge, Graph, Line, Station


#: Main lines that must be represented in the dataset.
MAIN_LINE_NAMES = (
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

#: Distances above this threshold (meters) are reported as suspicious.
MAX_REASONABLE_DISTANCE_M = 10000

LEVEL_ERROR = "ERROR"
LEVEL_WARNING = "WARNING"
LEVEL_INFO = "INFO"


class SubwayNetwork:
    """
    The Beijing Subway network.

    Station names are mapped to integer numbers (``station_to_number``) which are
    the vertices of ``graph``. Station numbers are assigned by this class.
    """

    def __init__(
        self,
        name: str = "Beijing Subway",
        data_source: str = "subway_data.json",
        version: str = "1.0",
    ) -> None:
        self.name = name
        self.data_source = data_source
        self.version = version
        self.graph = Graph()
        self.stations: Dict[str, Station] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_name: Dict[int, str] = {}
        self.lines: Dict[str, Line] = {}

    # ----- construction ------------------------------------------------------
    @classmethod
    def from_data(cls, data: Dict[str, Any]) -> "SubwayNetwork":
        """Build a network from the parsed ``subway_data.json`` content."""
        if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
            raise ValueError("Data must contain 'stations' and 'connections'")
        network = cls()
        for entry in data["stations"]:
            lines = [str(line) for line in entry.get("lines", [])]
            network.add_station(str(entry["name"]), lines)
        for conn in data["connections"]:
            network.add_connection(
                str(conn["source"]),
                str(conn["dest"]),
                conn["distance"],
                str(conn["line"]),
            )
        return network

    # ----- lookups -----------------------------------------------------------
    def has_station(self, name: str) -> bool:
        """Return True if the station name exists exactly."""
        return name in self.stations

    def station_names(self) -> List[str]:
        """Return all station names in registration order."""
        return list(self.stations.keys())

    def number_of(self, name: str) -> int:
        """Return the station number of a station name."""
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station '{name}'")
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the station name of a station number."""
        if number not in self.number_to_name:
            raise KeyError(f"Unknown station number {number}")
        return self.number_to_name[number]

    def standardize_name(self, raw: Optional[str]) -> Optional[str]:
        """
        Map user input to an official station name.

        Accepts surrounding whitespace, a trailing "站" suffix and
        case-insensitive matches. Returns None if no station matches.
        """
        if raw is None:
            return None
        name = " ".join(raw.strip().split())
        if not name:
            return None
        if name in self.stations:
            return name
        if name.endswith("站") and name[:-1] in self.stations:
            return name[:-1]
        if name + "站" in self.stations:
            return name + "站"
        lowered = {station.lower(): station for station in self.stations}
        return lowered.get(name.lower())

    def transfer_stations(self) -> List[str]:
        """Return the names of stations served by more than one line."""
        return [name for name, st in self.stations.items() if st.is_transfer_station]

    # ----- internal registration helpers ------------------------------------
    def _register_line_station(self, line_name: str, station_name: str) -> None:
        """Ensure a line exists and that it lists the station."""
        line = self.lines.get(line_name)
        if line is None:
            line = Line(name=line_name, is_main_line=line_name in MAIN_LINE_NAMES)
            self.lines[line_name] = line
        if station_name not in line.station_names:
            line.station_names.append(station_name)

    def _sync_station(self, name: str) -> None:
        """Mirror a station's line list into the graph."""
        self.graph.set_station_lines(name, self.stations[name].lines)

    # ----- data update operations -------------------------------------------
    def add_station(self, name: str, lines: Optional[List[str]] = None) -> int:
        """
        Add a station, or extend the lines of an existing station.

        Returns:
            The station number.
        """
        name = name.strip()
        if not name:
            raise ValueError("Station name must not be empty")
        lines = list(lines or [])
        if name in self.stations:
            station = self.stations[name]
            for line_name in lines:
                if line_name not in station.lines:
                    station.lines.append(line_name)
        else:
            number = len(self.number_to_name)
            station = Station(id=number, name=name, lines=[])
            for line_name in lines:
                if line_name not in station.lines:
                    station.lines.append(line_name)
            self.stations[name] = station
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
        self._sync_station(name)
        for line_name in station.lines:
            self._register_line_station(line_name, name)
        return self.station_to_number[name]

    def _get_or_create_station(self, name: str, line_name: str) -> int:
        """Return the number of a station, creating it on the given line if missing."""
        if name in self.stations:
            return self.station_to_number[name]
        return self.add_station(name, [line_name])

    def add_connection(self, source_name: str, dest_name: str, distance: float, line: str) -> None:
        """Add a direct connection between two stations on a line (distance in meters)."""
        source_name = source_name.strip()
        dest_name = dest_name.strip()
        source = self._get_or_create_station(source_name, line)
        dest = self._get_or_create_station(dest_name, line)
        self._register_line_station(line, source_name)
        self._register_line_station(line, dest_name)
        self.graph.add_edge(Edge(source, dest, distance, line))

    def add_line(
        self,
        name: str,
        station_names: List[str],
        distances: List[float],
        code: str = "",
        is_main_line: Optional[bool] = None,
    ) -> None:
        """
        Add a new line made of an ordered list of stations.

        Args:
            name: line name (must not already exist).
            station_names: ordered station names (at least two).
            distances: distance in meters between consecutive stations.
        """
        if not name:
            raise ValueError("Line name must not be empty")
        if name in self.lines:
            raise ValueError(f"Line '{name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        if any(d < 0 for d in distances):
            raise ValueError("distances must be non-negative")
        for station_name in station_names:
            self.add_station(station_name, [name])
        for index, distance in enumerate(distances):
            self.add_connection(station_names[index], station_names[index + 1], distance, name)
        line = self.lines[name]
        line.code = code
        if is_main_line is not None:
            line.is_main_line = is_main_line

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[List[str]] = None,
    ) -> None:
        """
        Rename a station and/or replace its list of lines.

        Raises:
            KeyError: if the station does not exist.
            ValueError: if the new name is already used.
        """
        if old_name not in self.stations:
            raise KeyError(f"Unknown station '{old_name}'")
        station = self.stations[old_name]

        if new_name and new_name != old_name:
            new_name = new_name.strip()
            if new_name in self.stations:
                raise ValueError(f"Station '{new_name}' already exists")
            number = self.station_to_number.pop(old_name)
            del self.stations[old_name]
            station.name = new_name
            self.stations[new_name] = station
            self.station_to_number[new_name] = number
            self.number_to_name[number] = new_name
            self.graph.station_lines.pop(old_name, None)
            for line in self.lines.values():
                line.station_names = [new_name if s == old_name else s for s in line.station_names]

        if lines is not None:
            new_lines = list(dict.fromkeys(lines))
            removed = [line_name for line_name in station.lines if line_name not in new_lines]
            station.lines = new_lines
            for line_name in removed:
                line = self.lines.get(line_name)
                if line and station.name in line.station_names:
                    line.station_names.remove(station.name)
            for line_name in new_lines:
                self._register_line_station(line_name, station.name)

        self._sync_station(station.name)

    def update_distance(self, station_a: str, station_b: str, distance: float, line: Optional[str] = None) -> int:
        """
        Update the distance of the connection(s) between two stations.

        Returns:
            Number of connections updated.

        Raises:
            KeyError: if no matching connection exists.
            ValueError: if the distance is negative.
        """
        if distance < 0:
            raise ValueError("distance must be non-negative")
        na = self.number_of(station_a)
        nb = self.number_of(station_b)
        edges = [e for e in self.graph.get_edges_between(na, nb) if line is None or e.line == line]
        if not edges:
            raise KeyError(f"No connection between '{station_a}' and '{station_b}'")
        for edge in edges:
            edge.distance = distance
        return len(edges)

    # ----- serialization -----------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Serialize the network to the ``subway_data.json`` layout."""
        stations = [
            {"name": name, "lines": list(st.lines)} for name, st in self.stations.items()
        ]
        connections = [
            {
                "source": self.name_of(edge.source),
                "dest": self.name_of(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    def save(self, path: str) -> None:
        """Write the current network to a JSON file."""
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)

    # ----- integrity check ---------------------------------------------------
    def check_integrity(self) -> List[Tuple[str, str]]:
        """
        Run data integrity checks.

        Checks performed:
            * coverage of main lines,
            * station data (lines present, no isolated stations),
            * connection consistency (lines match, no duplicates),
            * distance accuracy (positive and plausible values),
            * overall graph connectivity.

        Returns:
            A list of ``(level, message)`` tuples; level is ERROR, WARNING or INFO.
        """
        issues: List[Tuple[str, str]] = []

        # 1. Coverage of main lines.
        for line_name in MAIN_LINE_NAMES:
            line = self.lines.get(line_name)
            if line is None or not line.station_names:
                issues.append((LEVEL_ERROR, f"Main line '{line_name}' is missing from the dataset"))
            elif len(line.station_names) < 2:
                issues.append((LEVEL_WARNING, f"Main line '{line_name}' has fewer than two stations"))

        # 2. Station data.
        for name, station in self.stations.items():
            number = self.station_to_number[name]
            if not station.lines:
                issues.append((LEVEL_WARNING, f"Station '{name}' does not belong to any line"))
            if not self.graph.adjacent(number):
                issues.append((LEVEL_WARNING, f"Station '{name}' has no connections"))

        # 3 & 4. Connection consistency and distance accuracy.
        seen = set()
        for edge in self.graph.edges():
            a = self.name_of(edge.source)
            b = self.name_of(edge.dest)
            for endpoint in (a, b):
                if edge.line not in self.stations[endpoint].lines:
                    issues.append((
                        LEVEL_WARNING,
                        f"Connection {a} - {b} is on '{edge.line}', which is not listed for '{endpoint}'",
                    ))
            if edge.distance <= 0:
                issues.append((LEVEL_ERROR, f"Connection {a} - {b} has non-positive distance {edge.distance}"))
            elif edge.distance > MAX_REASONABLE_DISTANCE_M:
                issues.append((
                    LEVEL_WARNING,
                    f"Connection {a} - {b} distance {edge.distance} m exceeds {MAX_REASONABLE_DISTANCE_M} m",
                ))
            key = (min(a, b), max(a, b), edge.line)
            if key in seen:
                issues.append((LEVEL_WARNING, f"Duplicate connection {a} - {b} on '{edge.line}'"))
            seen.add(key)

        # 5. Connectivity.
        components = self._count_components()
        if components > 1:
            issues.append((LEVEL_WARNING, f"Network is split into {components} disconnected components"))

        if not any(level != LEVEL_INFO for level, _ in issues):
            issues.append((LEVEL_INFO, "All integrity checks passed"))
        return issues

    def _count_components(self) -> int:
        """Count connected components using breadth-first search."""
        visited = set()
        components = 0
        for start in self.graph.vertices():
            if start in visited:
                continue
            components += 1
            queue = deque([start])
            visited.add(start)
            while queue:
                node = queue.popleft()
                for edge in self.graph.adjacent(node):
                    nxt = edge.other(node)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
        return components
