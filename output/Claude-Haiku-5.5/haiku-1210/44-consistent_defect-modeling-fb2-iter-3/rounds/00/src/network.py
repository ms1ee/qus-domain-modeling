"""Subway network modelling, station resolution, data management and integrity checks."""

import difflib
import re
from typing import Any, Dict, List, Optional

from models import Edge, Graph, UnknownStationError

# Main lines that must be covered by the network data: (label, keyword).
MAIN_LINE_KEYWORDS = [
    ("Line 1", "1"),
    ("Line 2", "2"),
    ("Line 4", "4"),
    ("Line 5", "5"),
    ("Line 6", "6"),
    ("Line 8", "8"),
    ("Line 10", "10"),
    ("Line 13", "13"),
    ("Line 14", "14"),
    ("Line 15", "15"),
    ("Changping Line", "changping"),
    ("Yizhuang Line", "yizhuang"),
    ("Fangshan Line", "fangshan"),
    ("Airport Line", "airport"),
]

# Distance plausibility bounds for adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 15000


def _line_matches(line_name: str, keyword: str) -> bool:
    """Return True if a line name corresponds to a main-line keyword."""
    if keyword.isdigit():
        return keyword in re.findall(r"\d+", line_name)
    return keyword in line_name.lower()


def _normalize_name(name: str) -> str:
    """Normalise a station name for lenient matching (case, spaces, trailing '站')."""
    text = re.sub(r"\s+", "", name).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


class SubwayNetwork:
    """In-memory model of the subway network built from the dataset.

    Stations are assigned stable station numbers (e.g. ``S001``) in the order
    they are first registered. Connections are stored as listed; a reverse
    direction is inferred when the dataset does not list it, because subway
    tracks are used in both directions.
    """

    def __init__(self, data: Dict[str, Any]):
        self._stations: Dict[str, List[str]] = {}
        self._numbers: Dict[str, str] = {}
        self._names_by_number: Dict[str, str] = {}
        self._connections: List[Dict[str, Any]] = []

        for item in data.get("stations", []):
            self._ensure_station(item["name"], item.get("lines", []))
        for item in data.get("connections", []):
            line = item["line"]
            self._ensure_station(item["source"], [line])
            self._ensure_station(item["dest"], [line])
            self._upsert_connection(
                item["source"], item["dest"], int(round(item["distance"])), line
            )

    # -- internal helpers ---------------------------------------------------

    def _ensure_station(self, name: str, lines: List[str]) -> None:
        """Register a station if unknown and merge the given lines into it."""
        if name not in self._stations:
            self._stations[name] = []
            number = f"S{len(self._numbers) + 1:03d}"
            self._numbers[name] = number
            self._names_by_number[number] = name
        for line in lines:
            if line and line not in self._stations[name]:
                self._stations[name].append(line)

    def _upsert_connection(self, source: str, dest: str, distance: int, line: str) -> None:
        """Insert or update a directed connection."""
        for conn in self._connections:
            if conn["source"] == source and conn["dest"] == dest and conn["line"] == line:
                conn["distance"] = distance
                return
        self._connections.append(
            {"source": source, "dest": dest, "distance": distance, "line": line}
        )

    # -- read access --------------------------------------------------------

    def station_names(self) -> List[str]:
        """Return all station names, sorted."""
        return sorted(self._stations.keys())

    @property
    def station_to_number(self) -> Dict[str, str]:
        """Mapping from station name to station number (copy)."""
        return dict(self._numbers)

    def number_of(self, name: str) -> str:
        """Return the station number of a standard station name."""
        return self._numbers[name]

    def name_of(self, number: str) -> str:
        """Return the standard station name of a station number."""
        return self._names_by_number[number]

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station (copy)."""
        return list(self._stations.get(name, []))

    def line_names(self) -> List[str]:
        """Return all distinct line names found in the connections, sorted."""
        return sorted({conn["line"] for conn in self._connections})

    def line_stations(self, line: str) -> List[str]:
        """Return the sorted station names that appear on connections of a line."""
        names = set()
        for conn in self._connections:
            if conn["line"] == line:
                names.add(conn["source"])
                names.add(conn["dest"])
        return sorted(names)

    def connections(self) -> List[Dict[str, Any]]:
        """Return a copy of the connection records."""
        return [dict(conn) for conn in self._connections]

    # -- station resolution -------------------------------------------------

    def is_standard_name(self, raw: str) -> bool:
        """Return True if the input matches an official station name leniently."""
        text = (raw or "").strip()
        if text in self._stations:
            return True
        key = _normalize_name(text)
        return any(_normalize_name(name) == key for name in self._stations)

    def resolve_station(self, raw: str) -> str:
        """Resolve user input to an official station name.

        Exact matches are preferred, then lenient matches (case, whitespace,
        trailing '站'), then the nearest station by string similarity.

        Raises:
            UnknownStationError: If no station is reasonably close to the input.
        """
        text = (raw or "").strip()
        if not text:
            raise UnknownStationError("Station name cannot be empty")
        if text in self._stations:
            return text

        norm_map: Dict[str, str] = {}
        for name in self._stations:
            norm_map.setdefault(_normalize_name(name), name)

        key = _normalize_name(text)
        if key in norm_map:
            return norm_map[key]

        matches = difflib.get_close_matches(key, list(norm_map.keys()), n=1, cutoff=0.4)
        if not matches:
            raise UnknownStationError(
                f"Station '{text}' does not exist, please check the station name"
            )
        return norm_map[matches[0]]

    # -- graph construction ---------------------------------------------------

    def build_graph(self) -> Graph:
        """Build the weighted directed graph used by the path algorithms.

        Each listed connection becomes an edge in the listed direction. If the
        reverse direction is not listed, it is added as well, since subway
        tracks are traversable both ways.
        """
        graph = Graph()
        for name, lines in self._stations.items():
            graph.add_node(self._numbers[name])
            graph.set_station_lines(name, lines)

        listed = {(conn["source"], conn["dest"]) for conn in self._connections}
        for conn in self._connections:
            src_num = self._numbers[conn["source"]]
            dst_num = self._numbers[conn["dest"]]
            graph.add_edge(Edge(src_num, dst_num, conn["distance"], conn["line"]))
            if (conn["dest"], conn["source"]) not in listed:
                graph.add_edge(Edge(dst_num, src_num, conn["distance"], conn["line"]))
        return graph

    # -- data management ----------------------------------------------------

    def add_line(self, line_name: str, station_names: List[str], distances: List[int]) -> None:
        """Add a new line with its ordered station sequence and segment distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered stations along the line (at least two).
            distances: Distance in meters between consecutive stations.

        Raises:
            ValueError: On invalid input.
        """
        if not line_name or not line_name.strip():
            raise ValueError("Line name cannot be empty")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        if any(d <= 0 for d in distances):
            raise ValueError("All distances must be positive")

        for name in station_names:
            self._ensure_station(name, [line_name])
        for a, b, d in zip(station_names, station_names[1:], distances):
            self._upsert_connection(a, b, int(round(d)), line_name)
            self._upsert_connection(b, a, int(round(d)), line_name)

    def update_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[List[str]] = None,
    ) -> None:
        """Modify a station's name and/or lines. The station number is preserved.

        Raises:
            ValueError: If the station is unknown or the new name is taken.
        """
        if name not in self._stations:
            raise ValueError(f"Station '{name}' does not exist")
        if lines is not None:
            self._stations[name] = list(dict.fromkeys(lines))
        if new_name and new_name != name:
            if new_name in self._stations:
                raise ValueError(f"Station '{new_name}' already exists")
            self._stations[new_name] = self._stations.pop(name)
            number = self._numbers.pop(name)
            self._numbers[new_name] = number
            self._names_by_number[number] = new_name
            for conn in self._connections:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name

    def update_distance(self, station_a: str, station_b: str, distance: int) -> int:
        """Update the distance between two adjacent stations in both directions.

        Returns:
            The number of connection records updated.

        Raises:
            ValueError: If no connection exists or the distance is not positive.
        """
        if distance <= 0:
            raise ValueError("Distance must be positive")
        updated = 0
        for conn in self._connections:
            pair = (conn["source"], conn["dest"])
            if pair in ((station_a, station_b), (station_b, station_a)):
                conn["distance"] = int(round(distance))
                updated += 1
        if updated == 0:
            raise ValueError(f"No connection between '{station_a}' and '{station_b}'")
        return updated

    # -- integrity checks ---------------------------------------------------

    def check_integrity(self) -> List[str]:
        """Run data integrity checks.

        Checks main-line coverage, connection validity (endpoints, self-loops,
        duplicates, direction symmetry), and distance plausibility.

        Returns:
            A list of messages prefixed with 'ERROR:' or 'WARNING:'.
            An empty list means no issues were found.
        """
        issues: List[str] = []

        if not self._stations:
            issues.append("ERROR: no stations are defined")

        line_names = self.line_names()
        for label, keyword in MAIN_LINE_KEYWORDS:
            if not any(_line_matches(name, keyword) for name in line_names):
                issues.append(f"ERROR: main line '{label}' is not covered by the network data")

        connected = set()
        seen = set()
        directed = set()
        for conn in self._connections:
            src, dst, line, dist = conn["source"], conn["dest"], conn["line"], conn["distance"]
            connected.add(src)
            connected.add(dst)
            if src not in self._stations or dst not in self._stations:
                issues.append(f"ERROR: connection {src} -> {dst} references an unknown station")
            if src == dst:
                issues.append(f"ERROR: self-loop connection at '{src}' on {line}")
            if dist <= 0:
                issues.append(f"ERROR: non-positive distance {dist} between '{src}' and '{dst}'")
            elif dist < MIN_PLAUSIBLE_DISTANCE_M or dist > MAX_PLAUSIBLE_DISTANCE_M:
                issues.append(
                    f"WARNING: suspicious distance {dist} m between '{src}' and '{dst}' on {line}"
                )
            key = (src, dst, line)
            if key in seen:
                issues.append(f"WARNING: duplicate connection {src} -> {dst} on {line}")
            seen.add(key)
            directed.add((src, dst))

        for src, dst in sorted(directed):
            if (dst, src) not in directed:
                issues.append(f"WARNING: connection {src} -> {dst} has no listed reverse direction")

        for name in sorted(self._stations):
            if name not in connected:
                issues.append(f"WARNING: station '{name}' has no connections")
            if not self._stations[name]:
                issues.append(f"WARNING: station '{name}' has no line information")

        return issues
