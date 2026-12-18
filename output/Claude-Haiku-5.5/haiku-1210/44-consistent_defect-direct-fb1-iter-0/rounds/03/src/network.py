"""Subway network management: station registry, graph construction, updates and checks.

This module owns the mapping between official station names and the integer
station numbers used by the graph. Connections are treated as bidirectional:
for every connection listed in the data, the reverse edge on the same line is
added as well (unless the dataset already lists it). It also implements data
update operations and the data integrity check triggered by ``--check_data``.
"""

import difflib
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from .data_loader import DATA_FILE_PATH, load_subway_data
    from .models import Edge, Graph
except ImportError:
    from data_loader import DATA_FILE_PATH, load_subway_data
    from models import Edge, Graph

MAIN_LINES: List[str] = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Representative stations that must be present on their line.
REPRESENTATIVE_STATIONS: Dict[str, List[str]] = {
    "Line 1": ["Pingguoyuan", "Tiananmen East"],
    "Line 2": ["Xizhimen", "Dongzhimen"],
    "Line 5": ["Songjiazhuang"],
    "Line 10": ["Sanyuanqiao"],
    "Line 13": ["Xizhimen"],
}

MAX_SEGMENT_DISTANCE_M = 5000
MIN_SEGMENT_DISTANCE_M = 200
FUZZY_MATCH_CUTOFF = 0.6


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be matched to any known station."""

    def __init__(self, name: str) -> None:
        super().__init__(f"station '{name}' not found")
        self.name = name


def _key(name: str) -> str:
    """Normalise a station name for matching (case, spaces, suffixes, punctuation)."""
    text = re.sub(r"\s+", " ", str(name)).strip().lower()
    text = text.replace("\u2019", "'")
    if text.endswith(" station"):
        text = text[: -len(" station")]
    if text.endswith("站"):
        text = text[:-1]
    return re.sub(r"[\s'\-]", "", text)


class SubwayNetwork:
    """Station registry plus weighted graph of the subway network.

    Attributes:
        graph: The ``Graph`` instance holding station numbers and edges.
        station_to_number: Official station name -> station number.
        number_to_station: Station number -> official station name.
        line_stations: Line name -> list of station names on that line.
    """

    def __init__(self, data: Optional[Dict[str, Any]] = None, data_path: str = DATA_FILE_PATH) -> None:
        if data is None:
            data = load_subway_data(data_path)
        self.data = data
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.line_stations: Dict[str, List[str]] = {}
        self._name_index: Dict[str, str] = {}
        self._build()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        """Populate the registry and graph from the loaded dataset.

        Every connection yields an edge in its listed direction; if the reverse
        edge on the same line is not listed, it is added so that the subway
        network is traversable in both directions.
        """
        try:
            for st in self.data["stations"]:
                name = str(st["name"]).strip()
                lines = [str(x) for x in st.get("lines", [])]
                self._register_station(name, lines)
            for conn in self.data["connections"]:
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                line = str(conn["line"])
                distance = int(conn["distance"])
                s = self._register_station(src, [line])
                d = self._register_station(dst, [line])
                if not self.graph.find_edges(s, d, line):
                    self.graph.add_edge(Edge(s, d, distance, line))
                if not self.graph.find_edges(d, s, line):
                    self.graph.add_edge(Edge(d, s, distance, line))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid subway data: {exc}") from exc

    def _register_station(self, name: str, lines: Sequence[str] = ()) -> int:
        """Return the number of ``name``, creating the station if needed."""
        number = self.station_to_number.get(name)
        if number is None:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, [])
            self._name_index[_key(name)] = name
        for line in lines:
            self._link_station_line(name, line)
        return number

    def _link_station_line(self, name: str, line: str) -> None:
        """Record that station ``name`` is served by ``line``."""
        members = self.graph.station_lines.setdefault(name, [])
        if line not in members:
            members.append(line)
        stations = self.line_stations.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    # ---------------------------------------------------------------- lookup
    def standardize(self, name: str) -> Optional[str]:
        """Return the official station name matching ``name`` exactly (after normalisation), or None."""
        return self._name_index.get(_key(name))

    def has_station(self, name: str) -> bool:
        """Return True if ``name`` matches an official station."""
        return self.standardize(name) is not None

    def resolve(self, name: str) -> Tuple[str, bool]:
        """Resolve a user-provided name to an official station name.

        Returns:
            ``(official_name, exact)``; ``exact`` is False when the name was
            matched to the nearest station by fuzzy matching.

        Raises:
            StationNotFoundError: If no station is similar enough.
        """
        official = self.standardize(name)
        if official is not None:
            return official, True
        key = _key(name)
        if not key:
            raise StationNotFoundError(name)
        matches = difflib.get_close_matches(key, list(self._name_index.keys()), n=1, cutoff=FUZZY_MATCH_CUTOFF)
        if not matches:
            raise StationNotFoundError(name)
        return self._name_index[matches[0]], False

    def station_number(self, name: str) -> int:
        """Return the station number of an official or near-matching name."""
        official, _ = self.resolve(name)
        return self.station_to_number[official]

    def station_name(self, number: int) -> str:
        """Return the official name of a station number."""
        return self.number_to_station[number]

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        official, _ = self.resolve(name)
        return list(self.graph.station_lines.get(official, []))

    def all_station_names(self) -> List[str]:
        """Return all official station names, sorted."""
        return sorted(self.station_to_number.keys())

    def all_lines(self) -> List[str]:
        """Return all line names, sorted."""
        return sorted(self.line_stations.keys())

    def transfer_stations(self) -> List[str]:
        """Return names of stations served by more than one line."""
        return [n for n, lines in self.graph.station_lines.items() if len(lines) > 1]

    # ---------------------------------------------------------------- updates
    def add_line(self, line_name: str, station_names: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line with its ordered stations and segment distances (both directions).

        Unknown station names are created as new stations on the line.

        Raises:
            ValueError: On invalid or conflicting input.
        """
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_stations:
            raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        if any(int(d) <= 0 for d in distances):
            raise ValueError("segment distances must be positive")

        numbers: List[int] = []
        for name in station_names:
            name = str(name).strip()
            if not name:
                raise ValueError("station names must not be empty")
            official = self.standardize(name) or name
            numbers.append(self._register_station(official, [line_name]))
        for i, dist in enumerate(distances):
            a, b = numbers[i], numbers[i + 1]
            self.graph.add_edge(Edge(a, b, int(dist), line_name))
            self.graph.add_edge(Edge(b, a, int(dist), line_name))

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        add_lines: Optional[Sequence[str]] = None,
        remove_lines: Optional[Sequence[str]] = None,
    ) -> str:
        """Rename a station and/or change its line membership.

        Returns:
            The station's official name after modification.
        """
        official, _ = self.resolve(old_name)
        number = self.station_to_number[official]

        if new_name is not None and new_name.strip() and new_name.strip() != official:
            new = new_name.strip()
            if new in self.station_to_number:
                raise ValueError(f"station '{new}' already exists")
            del self.station_to_number[official]
            self.station_to_number[new] = number
            self.number_to_station[number] = new
            self._name_index.pop(_key(official), None)
            self._name_index[_key(new)] = new
            self.graph.station_lines[new] = self.graph.station_lines.pop(official, [])
            for stations in self.line_stations.values():
                for i, s in enumerate(stations):
                    if s == official:
                        stations[i] = new
            official = new

        for line in remove_lines or []:
            touches = any(
                e.line == line and (e.source == number or e.dest == number)
                for e in self.graph.edges()
            )
            if touches:
                raise ValueError(f"cannot remove line '{line}' from '{official}': connections still exist")
            members = self.graph.station_lines.get(official, [])
            if line in members:
                members.remove(line)
            stations = self.line_stations.get(line, [])
            if official in stations:
                stations.remove(official)

        for line in add_lines or []:
            self._link_station_line(official, line)
        return official

    def update_distance(
        self,
        source: str,
        dest: str,
        distance: int,
        line: Optional[str] = None,
        both_directions: bool = True,
    ) -> int:
        """Update the distance of an existing connection.

        Returns:
            The number of edges updated.

        Raises:
            ValueError: If the distance is not positive or no connection exists.
        """
        if distance <= 0:
            raise ValueError("distance must be positive")
        s = self.station_number(source)
        d = self.station_number(dest)
        count = 0
        for edge in self.graph.find_edges(s, d, line):
            edge.weight = int(distance)
            count += 1
        if both_directions:
            for edge in self.graph.find_edges(d, s, line):
                edge.weight = int(distance)
                count += 1
        if count == 0:
            raise ValueError(f"no connection between '{source}' and '{dest}'")
        return count

    # --------------------------------------------------------------- checks
    def check_integrity(self) -> Tuple[bool, List[str]]:
        """Run the data integrity checks.

        Checks station coverage of main lines and representative stations,
        connection integrity (self-loops, duplicates, connectivity) and
        distance accuracy (non-positive or implausible values).

        Returns:
            ``(passed, messages)``; ``passed`` is False if any ERROR was found.
        """
        messages: List[str] = []
        errors = 0

        def add(level: str, msg: str) -> None:
            nonlocal errors
            if level == "ERROR":
                errors += 1
            messages.append(f"{level}: {msg}")

        # 1. Station data coverage.
        for line in MAIN_LINES:
            count = len(self.line_stations.get(line, []))
            if count < 2:
                add("ERROR", f"main line '{line}' is missing or has fewer than 2 stations")
            else:
                add("OK", f"main line '{line}' covers {count} stations")
        for line, names in REPRESENTATIVE_STATIONS.items():
            for name in names:
                official = self.standardize(name)
                if official is None:
                    add("ERROR", f"representative station '{name}' of {line} not found")
                elif official not in self.line_stations.get(line, []):
                    add("ERROR", f"representative station '{official}' is not on {line}")

        # 2 & 3. Connection integrity and distance accuracy.
        seen = set()
        for edge in self.graph.edges():
            src = self.number_to_station[edge.source]
            dst = self.number_to_station[edge.dest]
            key = (edge.source, edge.dest, edge.line)
            if edge.source == edge.dest:
                add("ERROR", f"self-loop connection at '{src}' on {edge.line}")
            if key in seen:
                add("WARNING", f"duplicate connection {src} -> {dst} on {edge.line}")
            seen.add(key)
            if edge.weight <= 0:
                add("ERROR", f"non-positive distance {edge.weight}m for {src} -> {dst}")
            elif edge.weight > MAX_SEGMENT_DISTANCE_M:
                add("WARNING", f"unusually long distance {edge.weight}m for {src} -> {dst}")
            elif edge.weight < MIN_SEGMENT_DISTANCE_M:
                add("WARNING", f"unusually short distance {edge.weight}m for {src} -> {dst}")

        # 4. Connectivity.
        parent: Dict[int, int] = {v: v for v in self.graph.vertices()}

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for edge in self.graph.edges():
            ra, rb = find(edge.source), find(edge.dest)
            if ra != rb:
                parent[ra] = rb
        components = {find(v) for v in parent}
        if len(components) > 1:
            add("WARNING", f"network has {len(components)} disconnected components")
        else:
            add("OK", "network is fully connected")

        add("OK", f"{len(self.station_to_number)} stations, {self.graph.num_edges} directed connections")
        return errors == 0, messages
