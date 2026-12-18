"""Management of the Beijing Subway network data.

The :class:`SubwayNetwork` class converts the raw dataset into a
:class:`~models.Graph`, maintains the station-name/number mappings, provides
line information, supports data updates (adding lines, modifying stations,
updating distances) and performs data integrity checks.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be represented in the network.
REQUIRED_MAIN_LINES = (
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

# Distances above this value (meters) between adjacent stations are suspicious.
MAX_REASONABLE_DISTANCE_M = 10000

_STATION_SUFFIX = "站"


class SubwayNetwork:
    """Subway network model built from the dataset.

    Attributes:
        station_to_number: Mapping from station name to station number.
        number_to_station: Mapping from station number to station name.
        graph: Weighted undirected graph of the network.
        connections: Raw connection records (kept in sync with the graph).
        line_stations: Mapping from line name to its ordered station names.
    """

    def __init__(self, data: Optional[Dict[str, Any]] = None, path: Optional[str] = None) -> None:
        if data is None:
            data = load_subway_data(path if path is not None else DATA_FILE_PATH)
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph = Graph()
        self.connections: List[Dict[str, Any]] = []
        self.line_stations: Dict[str, List[str]] = {}
        self._load_warnings: List[str] = []
        self._build(data)

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _build(self, data: Dict[str, Any]) -> None:
        for station in data.get("stations", []):
            self._add_station(station["name"], station.get("lines", []))
        for conn in data.get("connections", []):
            self._add_connection(
                conn["source"], conn["dest"], int(conn["distance"]), conn["line"]
            )
        self._refresh_all_line_orders()

    def _add_station(self, name: str, lines: Sequence[str]) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        if name in self.station_to_number:
            existing = self.graph.get_station_lines(name)
            merged = existing + [line for line in lines if line not in existing]
            self.graph.set_station_lines(name, merged)
            return self.station_to_number[name]

        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_node(number)
        self.graph.set_station_lines(name, lines)
        return number

    def _add_connection(self, source: str, dest: str, distance: int, line: str) -> None:
        for name in (source, dest):
            if name not in self.station_to_number:
                self._load_warnings.append(f"Connection references unknown station '{name}'")
                self._add_station(name, [])
        a = self.station_to_number[source]
        b = self.station_to_number[dest]
        self.graph.add_edge(Edge(a, b, distance, line))
        self.connections.append(
            {"source": source, "dest": dest, "distance": distance, "line": line}
        )

    def _order_line(self, line: str) -> List[str]:
        """Return the station names of a line in travel order."""
        adjacency: Dict[str, set] = defaultdict(set)
        for conn in self.connections:
            if conn["line"] == line:
                adjacency[conn["source"]].add(conn["dest"])
                adjacency[conn["dest"]].add(conn["source"])
        if not adjacency:
            return []

        endpoints = sorted(n for n in adjacency if len(adjacency[n]) <= 1)
        start = endpoints[0] if endpoints else sorted(adjacency)[0]
        order = [start]
        seen = {start}
        current = start
        while True:
            next_candidates = [n for n in sorted(adjacency[current]) if n not in seen]
            if not next_candidates:
                break
            current = next_candidates[0]
            order.append(current)
            seen.add(current)
        for name in sorted(adjacency):
            if name not in seen:
                order.append(name)
                seen.add(name)
        return order

    def _refresh_line_order(self, line: str) -> None:
        self.line_stations[line] = self._order_line(line)

    def _refresh_all_line_orders(self) -> None:
        self.line_stations = {}
        for line in sorted({conn["line"] for conn in self.connections}):
            self._refresh_line_order(line)

    # ------------------------------------------------------------------
    # Station queries
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize(name: str) -> str:
        text = name.strip().casefold()
        if len(text) > 1 and text.endswith(_STATION_SUFFIX):
            text = text[:-1]
        return text

    def station_names(self) -> List[str]:
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def has_station(self, name: str) -> bool:
        """Exact-match existence check."""
        return name in self.station_to_number

    def resolve_station(self, name: Optional[str]) -> Optional[str]:
        """Standardize a user-supplied station name to the official name.

        Matching is tolerant to surrounding whitespace, letter case and a
        trailing Chinese "站" suffix. Returns None if no station matches.
        """
        if not name or not name.strip():
            return None
        text = name.strip()
        if text in self.station_to_number:
            return text
        target = self._normalize(text)
        for station in self.station_to_number:
            if self._normalize(station) == target:
                return station
        return None

    def number_of(self, name: str) -> int:
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise KeyError(f"Unknown station: {name}")
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the station name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name: str) -> List[str]:
        """Return all lines serving a station (registered lines plus incident edges)."""
        number = self.number_of(name)
        lines = self.graph.get_station_lines(name)
        for edge in self.graph.adjacent(number):
            if edge.line not in lines:
                lines.append(edge.line)
        return lines

    def transfer_stations(self) -> Dict[str, List[str]]:
        """Return stations served by more than one line, mapped to their lines."""
        result: Dict[str, List[str]] = {}
        for name in self.station_names():
            lines = self.lines_of(name)
            if len(lines) > 1:
                result[name] = lines
        return result

    # ------------------------------------------------------------------
    # Line queries
    # ------------------------------------------------------------------
    def line_names(self) -> List[str]:
        """Return all line names, sorted."""
        return sorted(self.line_stations)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the ordered station names of a line."""
        return list(self.line_stations.get(line, []))

    def resolve_line(self, text: Optional[str]) -> Optional[str]:
        """Standardize a user-supplied line name (e.g. "1" -> "Line 1")."""
        if not text or not text.strip():
            return None
        value = text.strip()
        if value in self.line_stations:
            return value
        folded = value.casefold()
        for line in self.line_stations:
            if line.casefold() == folded:
                return line
        for line in self.line_stations:
            if line.casefold() == f"line {folded}":
                return line
        return None

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name: str, stations: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line described by an ordered station list and segment distances.

        Stations that do not yet exist are created. ``distances[i]`` is the
        distance in meters between ``stations[i]`` and ``stations[i + 1]``.

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_stations:
            raise ValueError(f"Line '{line_name}' already exists")
        names = [s.strip() for s in stations]
        if len(names) < 2 or any(not n for n in names):
            raise ValueError("A line needs at least two non-empty station names")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        if any(d <= 0 for d in distances):
            raise ValueError("All distances must be positive")

        for name in names:
            self._add_station(name, [line_name])
        for index, distance in enumerate(distances):
            self._add_connection(names[index], names[index + 1], int(distance), line_name)
        self._refresh_line_order(line_name)

    def modify_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[Sequence[str]] = None,
    ) -> str:
        """Modify a station's name and/or the lines serving it.

        Returns the (possibly new) official name of the station.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already in use.
        """
        station = self.resolve_station(name)
        if station is None:
            raise KeyError(f"Unknown station: {name}")
        number = self.station_to_number[station]

        if lines is not None:
            self.graph.set_station_lines(station, lines)

        target = station
        if new_name and new_name.strip() and new_name.strip() != station:
            target = new_name.strip()
            if target in self.station_to_number:
                raise ValueError(f"Station '{target}' already exists")
            del self.station_to_number[station]
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(station, [])
            for conn in self.connections:
                if conn["source"] == station:
                    conn["source"] = target
                if conn["dest"] == station:
                    conn["dest"] = target
            for line, order in self.line_stations.items():
                self.line_stations[line] = [target if s == station else s for s in order]
        return target

    def update_distance(
        self, a: str, b: str, distance: int, line: Optional[str] = None
    ) -> int:
        """Update the distance between two adjacent stations.

        Returns the number of undirected connections updated.

        Raises:
            KeyError: If a station or the connection does not exist.
            ValueError: If the distance is not positive.
        """
        station_a = self.resolve_station(a)
        station_b = self.resolve_station(b)
        if station_a is None or station_b is None:
            raise KeyError(f"Unknown station: {a if station_a is None else b}")
        if distance <= 0:
            raise ValueError("Distance must be positive")
        updated = self.graph.update_distance(
            self.number_of(station_a), self.number_of(station_b), int(distance), line
        )
        for conn in self.connections:
            if {conn["source"], conn["dest"]} == {station_a, station_b} and (
                line is None or conn["line"] == line
            ):
                conn["distance"] = int(distance)
        return updated

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self) -> List[str]:
        """Run data integrity checks.

        Verifies main-line coverage, connection consistency (endpoints exist,
        bidirectional pairs with equal distances), distance plausibility and
        station/line consistency.

        Returns:
            A list of human-readable problem descriptions. Empty if no issue
            was found.
        """
        issues: List[str] = list(self._load_warnings)

        # 1. Station/line coverage
        present_lines = set(self.line_names())
        for required in REQUIRED_MAIN_LINES:
            if required not in present_lines:
                issues.append(f"Main line '{required}' is missing from the network")
            elif len(self.line_stations.get(required, [])) < 2:
                issues.append(f"Main line '{required}' has fewer than two stations")

        # 2. Connection integrity
        index: Dict[tuple, List[int]] = defaultdict(list)
        for conn in self.connections:
            index[(conn["source"], conn["dest"], conn["line"])].append(conn["distance"])

        for conn in self.connections:
            label = f"{conn['source']} - {conn['dest']} ({conn['line']})"
            if conn["source"] not in self.station_to_number or conn["dest"] not in self.station_to_number:
                issues.append(f"Connection {label} references an unknown station")
            if conn["source"] == conn["dest"]:
                issues.append(f"Connection {label} is a self-loop")
            reverse = index.get((conn["dest"], conn["source"], conn["line"]))
            if not reverse:
                issues.append(f"Connection {label} has no reverse (bidirectional) connection")
            elif conn["distance"] not in reverse:
                issues.append(f"Connection {label} has inconsistent distances in both directions")

            # 3. Distance accuracy
            distance = conn["distance"]
            if not isinstance(distance, int) or distance <= 0:
                issues.append(f"Connection {label} has an invalid distance: {distance}")
            elif distance > MAX_REASONABLE_DISTANCE_M:
                issues.append(f"Connection {label} has a suspiciously large distance: {distance} m")

        # 4. Station/line consistency
        for name in self.station_names():
            number = self.station_to_number[name]
            incident = self.graph.adjacent(number)
            if not incident:
                issues.append(f"Station '{name}' has no connections")
                continue
            incident_lines = {edge.line for edge in incident}
            for line in self.graph.get_station_lines(name):
                if line not in incident_lines:
                    issues.append(f"Station '{name}' lists line '{line}' but has no connection on it")

        return issues
