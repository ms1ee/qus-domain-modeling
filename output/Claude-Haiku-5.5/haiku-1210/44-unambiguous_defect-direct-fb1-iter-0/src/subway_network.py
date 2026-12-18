"""Subway network model and data management.

Builds the weighted undirected graph from ``subway_data.json`` content,
assigns station numbers, keeps line information, provides station name
standardisation, data update operations and integrity checks.
"""

from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph

# Lines the network is expected to cover (PRD section 4.1).
REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Representative stations used for coverage checks: line -> station names.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "西单", "国贸"],
    "Line 2": ["西直门", "建国门"],
    "Line 4": ["圆明园"],
    "Line 5": ["宋家庄"],
    "Line 10": ["国贸"],
    "Line 13": ["西直门"],
}

# Plausible inter-station distance bounds in meters (used for accuracy warnings).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 8000


def normalize_text(text) -> str:
    """Normalise a station or line name for lenient matching.

    Removes all whitespace (including full-width spaces), lowercases ASCII
    letters, and strips a trailing Chinese "站" character.
    """
    cleaned = "".join(str(text).split()).replace("\u3000", "").lower()
    if cleaned.endswith("站") and len(cleaned) > 1:
        cleaned = cleaned[:-1]
    return cleaned


def _parse_distance(value) -> int:
    """Parse a distance value into a positive whole number of meters."""
    if isinstance(value, bool):
        raise ValueError("distance must be a number")
    if isinstance(value, (int, float)):
        meters = int(round(value))
    elif isinstance(value, str) and value.strip().isdigit():
        meters = int(value.strip())
    else:
        raise ValueError("distance must be a number")
    if meters <= 0:
        raise ValueError("distance must be positive")
    return meters


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        graph: ``Graph`` instance holding edges between station numbers.
        station_to_number: Mapping official station name -> station number.
        number_to_name: Mapping station number -> official station name.
        line_stations: Mapping line name -> ordered list of station names.
        build_issues: Messages describing records skipped or repaired while loading.
    """

    def __init__(self, data=None, path=None):
        if data is None:
            data = load_subway_data(path if path is not None else DATA_FILE_PATH)
        if not isinstance(data, dict):
            raise ValueError("network data must be a dictionary")
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = {}
        self.line_stations = {}
        self.build_issues = []
        self._next_number = 0
        self._build(data)

    # ----- construction ------------------------------------------------------
    def _build(self, data):
        stations = data.get("stations", [])
        connections = data.get("connections", [])

        for index, record in enumerate(stations):
            try:
                name = str(record["name"]).strip()
                lines = [str(x).strip() for x in record.get("lines", []) if str(x).strip()]
            except (KeyError, TypeError, AttributeError) as exc:
                self.build_issues.append(f"station #{index} skipped: {exc}")
                continue
            if not name:
                self.build_issues.append(f"station #{index} skipped: empty name")
                continue
            self._register_station(name)
            for line in lines:
                self._add_membership(name, line)

        for index, record in enumerate(connections):
            try:
                src = str(record["source"]).strip()
                dst = str(record["dest"]).strip()
                line = str(record["line"]).strip()
                distance = _parse_distance(record["distance"])
            except (KeyError, TypeError, ValueError) as exc:
                self.build_issues.append(f"connection #{index} skipped: {exc}")
                continue
            if src == dst:
                self.build_issues.append(f"connection #{index} skipped: self-loop at '{src}'")
                continue
            for name in (src, dst):
                if name not in self.station_to_number:
                    self.build_issues.append(
                        f"station '{name}' used by a connection but not listed; added"
                    )
                    self._register_station(name)
            if not self._add_connection(src, dst, distance, line):
                self.build_issues.append(
                    f"connection #{index} skipped: duplicate {src} - {dst} on {line}"
                )
                continue
            self._add_membership(src, line)
            self._add_membership(dst, line)

        line_order = {}
        for name in self.station_names():
            for line in self.graph.get_station_lines(name):
                line_order.setdefault(line, None)
        for line in line_order:
            self.line_stations[line] = self._order_line(line)

    def _register_station(self, name) -> int:
        """Register a station name, returning its (possibly existing) number."""
        if name in self.station_to_number:
            return self.station_to_number[name]
        number = self._next_number
        self._next_number += 1
        self.station_to_number[name] = number
        self.number_to_name[number] = name
        self.graph.add_node(number)
        self.graph.station_lines.setdefault(name, [])
        return number

    def _add_membership(self, name, line):
        """Record that station ``name`` is served by ``line``."""
        lines = self.graph.station_lines.setdefault(name, [])
        if line not in lines:
            lines.append(line)

    def _add_connection(self, src, dst, distance, line) -> bool:
        """Add an edge between two registered stations; False if it already exists."""
        u = self.station_to_number[src]
        v = self.station_to_number[dst]
        for edge in self.graph.edges_between(u, v):
            if edge.line == line:
                return False
        self.graph.add_edge(Edge(u, v, distance, line))
        return True

    def _order_line(self, line):
        """Return the stations of a line in travel order (BFS from endpoints)."""
        members = [n for n in self.station_names() if line in self.graph.get_station_lines(n)]
        member_numbers = [self.station_to_number[n] for n in members]
        member_set = set(member_numbers)
        adjacency = {num: [] for num in member_numbers}
        for num in member_numbers:
            for edge in self.graph.adj(num):
                if edge.line == line and edge.other(num) in member_set:
                    adjacency[num].append(edge.other(num))

        starts = [num for num in member_numbers if len(adjacency[num]) <= 1] + member_numbers
        visited = set()
        ordered = []
        for start in starts:
            if start in visited:
                continue
            visited.add(start)
            queue = deque([start])
            while queue:
                current = queue.popleft()
                ordered.append(current)
                for neighbour in adjacency[current]:
                    if neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
        return [self.number_to_name[num] for num in ordered]

    # ----- queries -----------------------------------------------------------
    def station_names(self) -> list:
        """Return all official station names ordered by station number."""
        return [self.number_to_name[i] for i in sorted(self.number_to_name)]

    def has_station(self, name) -> bool:
        """Return True if ``name`` exactly matches an official station name."""
        return name in self.station_to_number

    def number_of(self, name) -> int:
        """Return the station number for an official station name.

        Raises:
            ValueError: If the station is unknown.
        """
        if name not in self.station_to_number:
            raise ValueError(f"unknown station '{name}'")
        return self.station_to_number[name]

    def name_of(self, number) -> str:
        """Return the official name for a station number."""
        return self.number_to_name[number]

    def standardize_name(self, name):
        """Return the official station name matching ``name`` leniently, or None."""
        if name is None:
            return None
        text = str(name).strip()
        if not text:
            return None
        if text in self.station_to_number:
            return text
        key = normalize_text(text)
        for official in self.station_to_number:
            if normalize_text(official) == key:
                return official
        return None

    def lines_of(self, station_name) -> list:
        """Return the lines serving an official station name."""
        return self.graph.get_station_lines(station_name)

    def line_names(self) -> list:
        """Return all line names."""
        return list(self.line_stations.keys())

    def standardize_line(self, name):
        """Return the official line name matching ``name`` leniently, or None."""
        if name is None:
            return None
        key = normalize_text(name)
        if not key:
            return None
        for official in self.line_stations:
            if normalize_text(official) == key:
                return official
        return None

    def stations_on_line(self, line) -> list:
        """Return the ordered station names of an official line."""
        return list(self.line_stations.get(line, []))

    # ----- data update operations -------------------------------------------
    def add_line(self, line, stations, distances):
        """Add a new line with its ordered stations and inter-station distances.

        Args:
            line: New line name.
            stations: Ordered list of station names (existing stations are reused).
            distances: Distances in meters between consecutive stations
                (length ``len(stations) - 1``).

        Raises:
            ValueError: On duplicate line names, invalid sequences or distances.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("line name must not be empty")
        if self.standardize_line(line) is not None:
            raise ValueError(f"line '{line}' already exists")
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")

        resolved = []
        for raw in stations:
            name = self.standardize_name(raw) or str(raw).strip()
            if not name:
                raise ValueError("station names must not be empty")
            resolved.append(name)
        if len(set(resolved)) != len(resolved):
            raise ValueError("station sequence must not repeat stations")

        parsed = [_parse_distance(d) for d in distances]

        for name in resolved:
            self._register_station(name)
            self._add_membership(name, line)
        for index, distance in enumerate(parsed):
            src, dst = resolved[index], resolved[index + 1]
            if not self._add_connection(src, dst, distance, line):
                raise ValueError(f"connection {src} - {dst} already exists on {line}")
        self.line_stations[line] = list(resolved)

    def modify_station(self, name, new_name=None, add_lines=None):
        """Rename a station and/or add lines to it.

        Returns:
            The (possibly new) official name of the station.

        Raises:
            ValueError: If the station is unknown or the new name is taken.
        """
        official = self.standardize_name(name)
        if official is None:
            raise ValueError(f"unknown station '{name}'")
        target = official

        if new_name is not None and new_name.strip() and new_name.strip() != official:
            candidate = new_name.strip()
            if candidate in self.station_to_number:
                raise ValueError(f"station '{candidate}' already exists")
            number = self.station_to_number.pop(official)
            self.station_to_number[candidate] = number
            self.number_to_name[number] = candidate
            self.graph.station_lines[candidate] = self.graph.station_lines.pop(official, [])
            for line, members in self.line_stations.items():
                self.line_stations[line] = [candidate if s == official else s for s in members]
            target = candidate

        for line in add_lines or []:
            line = str(line).strip()
            if not line:
                continue
            official_line = self.standardize_line(line) or line
            self._add_membership(target, official_line)
            members = self.line_stations.setdefault(official_line, [])
            if target not in members:
                members.append(target)
        return target

    def update_distance(self, name_a, name_b, distance, line=None) -> int:
        """Update the distance between two adjacent stations.

        Args:
            name_a, name_b: Official station names (or lenient matches).
            distance: New distance in meters.
            line: Optional line name restricting which connection is updated.

        Returns:
            Number of connections updated.

        Raises:
            ValueError: If the stations are unknown, not directly connected, or
                the distance is invalid.
        """
        official_a = self.standardize_name(name_a)
        official_b = self.standardize_name(name_b)
        if official_a is None or official_b is None:
            raise ValueError("unknown station in distance update")
        meters = _parse_distance(distance)
        u = self.station_to_number[official_a]
        v = self.station_to_number[official_b]
        edges = [e for e in self.graph.edges_between(u, v) if line is None or e.line == line]
        if not edges:
            raise ValueError(f"no direct connection between '{official_a}' and '{official_b}'")
        for edge in edges:
            edge.distance = meters
        return len(edges)

    def to_data(self) -> dict:
        """Export the current network in the ``subway_data.json`` structure."""
        stations = [
            {"name": name, "lines": self.graph.get_station_lines(name)}
            for name in self.station_names()
        ]
        connections = [
            {
                "source": self.number_to_name[edge.source],
                "dest": self.number_to_name[edge.dest],
                "distance": int(round(edge.distance)),
                "line": edge.line,
            }
            for edge in self.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    def save(self, path=None):
        """Persist the current network to a JSON file (defaults to the data file)."""
        save_subway_data(self.to_data(), path if path is not None else DATA_FILE_PATH)

    # ----- integrity checks --------------------------------------------------
    def check_integrity(self) -> dict:
        """Run data integrity checks.

        Returns:
            dict with keys ``errors`` (list[str]), ``warnings`` (list[str]),
            ``stations`` (int) and ``connections`` (int).
        """
        errors = []
        warnings = list(self.build_issues)

        # Coverage: required lines and representative stations.
        for line in REQUIRED_LINES:
            if self.standardize_line(line) is None:
                warnings.append(f"required line '{line}' is not present in the data")
        for line, samples in REPRESENTATIVE_STATIONS.items():
            official_line = self.standardize_line(line)
            if official_line is None:
                continue
            for sample in samples:
                official = self.standardize_name(sample)
                if official is None:
                    warnings.append(f"representative station '{sample}' of {line} is missing")
                elif official_line not in self.lines_of(official):
                    warnings.append(f"station '{official}' is not recorded on {line}")

        # Connection integrity: endpoints must serve the connection's line.
        for edge in self.graph.edges():
            src_name = self.number_to_name[edge.source]
            dst_name = self.number_to_name[edge.dest]
            for name in (src_name, dst_name):
                if edge.line not in self.lines_of(name):
                    errors.append(
                        f"station '{name}' is connected on {edge.line} but not listed on it"
                    )

        # Connectivity of each line.
        for line, members in self.line_stations.items():
            if not members:
                errors.append(f"line '{line}' has no stations")
                continue
            member_set = {self.station_to_number[n] for n in members if n in self.station_to_number}
            start = self.station_to_number[members[0]]
            visited = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for edge in self.graph.adj(current):
                    if edge.line != line:
                        continue
                    neighbour = edge.other(current)
                    if neighbour in member_set and neighbour not in visited:
                        visited.add(neighbour)
                        queue.append(neighbour)
            if visited != member_set:
                errors.append(f"line '{line}' is disconnected")

        # Isolated stations.
        for name in self.station_names():
            if not self.graph.adj(self.station_to_number[name]):
                warnings.append(f"station '{name}' has no connections")

        # Distance accuracy.
        for edge in self.graph.edges():
            label = (
                f"{self.number_to_name[edge.source]} - {self.number_to_name[edge.dest]} "
                f"on {edge.line}"
            )
            if edge.distance <= 0:
                errors.append(f"non-positive distance {edge.distance} m for {label}")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
                warnings.append(f"suspicious distance {edge.distance} m for {label}")

        return {
            "errors": errors,
            "warnings": warnings,
            "stations": len(self.station_to_number),
            "connections": self.graph.E,
        }
