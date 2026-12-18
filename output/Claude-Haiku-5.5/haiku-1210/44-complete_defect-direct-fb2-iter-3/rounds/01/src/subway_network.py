"""Subway network management.

``SubwayNetwork`` owns the station registry (name <-> number mapping), the
raw connection records, the derived weighted ``Graph``, and the data
management operations: integrity checks, adding lines, renaming or
re-lining stations, and updating distances.
"""

from collections import deque

import data_loader
from models import Edge, Graph

MAIN_LINES = [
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
]

# Representative stations used for data coverage checks (warnings only).
REPRESENTATIVE_STATIONS = {
    "Line 1": "Tiananmen East",
    "Line 2": "Qianmen",
    "Line 4": "Xizhimen",
    "Line 5": "Dongdan",
    "Line 6": "Beihai North",
    "Line 8": "Nanluoguxiang",
    "Line 10": "Guomao",
    "Line 13": "Xierqi",
}

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 5000


class SubwayNetwork:
    """Registry of stations and connections plus the derived weighted graph.

    Attributes:
        station_to_number: Mapping of station name to station number.
        number_to_station: List where index is the station number and value the name.
        graph: The current ``Graph`` built from the connection records.
    """

    def __init__(self, data=None):
        self.station_to_number = {}
        self.number_to_station = []
        self._station_lines = {}
        self._connections = []
        self.graph = Graph()
        if data is not None:
            self._load(data)
        self._rebuild_graph()

    @classmethod
    def from_file(cls, path=data_loader.DATA_FILE_PATH):
        """Create a network from the JSON dataset file."""
        return cls(data_loader.load_subway_data(path))

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _load(self, data):
        for station in data.get("stations", []):
            name = str(station.get("name", "")).strip()
            if not name:
                continue
            self._ensure_station(name, station.get("lines", []))
        for conn in data.get("connections", []):
            record = self._normalize_connection(conn)
            self._connections.append(record)
            # Connection endpoints missing from the station list are registered
            # so that they remain visible to the integrity checks.
            for endpoint in (record["source"], record["dest"]):
                if endpoint:
                    self._ensure_station(endpoint, [])

    @staticmethod
    def _normalize_connection(conn):
        return {
            "source": str(conn.get("source", "")).strip(),
            "dest": str(conn.get("dest", "")).strip(),
            "distance": conn.get("distance"),
            "line": str(conn.get("line", "")).strip(),
        }

    def _ensure_station(self, name, lines=()):
        if name not in self.station_to_number:
            number = len(self.number_to_station)
            self.number_to_station.append(name)
            self.station_to_number[name] = number
            self._station_lines[name] = []
        for line in lines:
            line = str(line).strip()
            if line and line not in self._station_lines[name]:
                self._station_lines[name].append(line)
        return self.station_to_number[name]

    def _is_valid_connection(self, record):
        src, dst = record["source"], record["dest"]
        distance = record["distance"]
        return (
            src in self.station_to_number
            and dst in self.station_to_number
            and src != dst
            and isinstance(distance, int)
            and not isinstance(distance, bool)
            and distance > 0
        )

    def _rebuild_graph(self):
        """Rebuild the weighted graph from the station and connection records."""
        graph = Graph()
        for name, number in self.station_to_number.items():
            graph.add_vertex(number)
            graph.set_station_lines(name, self._station_lines[name])
        for record in self._connections:
            if not self._is_valid_connection(record):
                continue
            graph.add_edge(
                Edge(
                    self.station_to_number[record["source"]],
                    self.station_to_number[record["dest"]],
                    record["distance"],
                    record["line"],
                )
            )
        self.graph = graph

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return the sorted list of all station names."""
        return sorted(self.station_to_number)

    def station_lines(self, name):
        """Return the list of lines serving the given (canonical) station name."""
        return list(self._station_lines.get(name, []))

    def resolve_station(self, name):
        """Return the canonical station name for user input, or None.

        Matching ignores surrounding whitespace and letter case. Returns None
        if the name is unknown or ambiguous.
        """
        if not isinstance(name, str):
            return None
        key = name.strip()
        if key in self.station_to_number:
            return key
        folded = key.casefold()
        matches = [n for n in self.number_to_station if n.casefold() == folded]
        return matches[0] if len(matches) == 1 else None

    def suggest_stations(self, name, limit=3):
        """Return up to ``limit`` station names similar to ``name``."""
        import difflib

        return difflib.get_close_matches(name, self.station_names(), n=limit, cutoff=0.6)

    def line_names(self):
        """Return the sorted list of all line names in the dataset."""
        lines = set()
        for station_lines in self._station_lines.values():
            lines.update(station_lines)
        for record in self._connections:
            if record["line"]:
                lines.add(record["line"])
        return sorted(lines)

    def stations_on_line(self, line):
        """Return the sorted station names that appear in connections of ``line``."""
        names = set()
        for record in self._connections:
            if record["line"] == line:
                names.add(record["source"])
                names.add(record["dest"])
        return sorted(names)

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line, stations, distances):
        """Add a new line described by an ordered station list and segment distances.

        Args:
            line: New line name.
            stations: Ordered list of station names on the line (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: On duplicate line names or inconsistent input.
        """
        line = str(line).strip()
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.line_names():
            raise ValueError(f"Line '{line}' already exists")
        stations = [str(s).strip() for s in stations]
        if len(stations) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("Station list of a line must not contain duplicates")
        if len(distances) != len(stations) - 1:
            raise ValueError("Number of distances must equal number of stations minus one")
        for name in stations:
            self._ensure_station(name, [line])
        for src, dst, dist in zip(stations, stations[1:], distances):
            self._connections.append(
                {"source": src, "dest": dst, "distance": dist, "line": line}
            )
        self._rebuild_graph()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used by another station.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise KeyError(f"Station '{name}' does not exist")
        if lines is not None:
            self._station_lines[canonical] = list(dict.fromkeys(str(l).strip() for l in lines))
        if new_name is not None:
            new_name = str(new_name).strip()
            if new_name and new_name != canonical:
                if new_name in self.station_to_number:
                    raise ValueError(f"Station '{new_name}' already exists")
                number = self.station_to_number.pop(canonical)
                self.station_to_number[new_name] = number
                self.number_to_station[number] = new_name
                self._station_lines[new_name] = self._station_lines.pop(canonical)
                for record in self._connections:
                    if record["source"] == canonical:
                        record["source"] = new_name
                    if record["dest"] == canonical:
                        record["dest"] = new_name
        self._rebuild_graph()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of every connection between two stations.

        Args:
            source: First station name.
            dest: Second station name.
            distance: New distance in meters (positive integer).
            line: Optionally restrict the update to connections of this line.

        Returns:
            int: Number of connection records updated.

        Raises:
            ValueError: If distance is not a positive integer.
            KeyError: If no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        a = self.resolve_station(source)
        b = self.resolve_station(dest)
        if a is None or b is None:
            raise KeyError(f"Unknown station in pair '{source}', '{dest}'")
        pair = frozenset((a, b))
        matched = 0
        for record in self._connections:
            if frozenset((record["source"], record["dest"])) == pair and (
                line is None or record["line"] == line
            ):
                record["distance"] = distance
                matched += 1
        if matched == 0:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        self._rebuild_graph()
        return matched

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run all data integrity checks.

        Returns:
            tuple: ``(errors, warnings)``, two lists of human-readable messages.
            Errors indicate structural problems; warnings indicate coverage or
            plausibility concerns.
        """
        errors = []
        warnings = []

        # Coverage checks
        present_lines = set(self.line_names())
        for line in MAIN_LINES:
            if line not in present_lines:
                warnings.append(f"Main line '{line}' is not present in the dataset")
        for line, station in REPRESENTATIVE_STATIONS.items():
            if station not in self.station_to_number:
                warnings.append(
                    f"Representative station '{station}' of {line} is not in the dataset"
                )

        # Connection checks
        seen_keys = set()
        for record in self._connections:
            src, dst = record["source"], record["dest"]
            dist = record["distance"]
            line = record["line"]
            label = f"connection {src!r} -> {dst!r} on {line!r}"
            if src not in self.station_to_number or dst not in self.station_to_number:
                errors.append(f"{label}: refers to an unknown station")
                continue
            if src == dst:
                errors.append(f"{label}: source and destination are the same")
                continue
            if not isinstance(dist, int) or isinstance(dist, bool) or dist <= 0:
                errors.append(f"{label}: distance must be a positive integer, got {dist!r}")
            elif dist < MIN_REASONABLE_DISTANCE_M or dist > MAX_REASONABLE_DISTANCE_M:
                warnings.append(
                    f"{label}: distance {dist} m is outside the expected range "
                    f"{MIN_REASONABLE_DISTANCE_M}-{MAX_REASONABLE_DISTANCE_M} m"
                )
            key = (frozenset((src, dst)), line)
            if key in seen_keys:
                errors.append(f"{label}: duplicate connection")
            seen_keys.add(key)
            for endpoint in (src, dst):
                if line not in self._station_lines.get(endpoint, []):
                    warnings.append(
                        f"station {endpoint!r} is used on {line!r} but not listed as serving it"
                    )

        # Station checks
        served = set()
        for record in self._connections:
            served.add(record["source"])
            served.add(record["dest"])
        for name in self.number_to_station:
            if name not in served:
                warnings.append(f"Station {name!r} has no connections")

        # Connectivity check
        adjacency = {number: set() for number in self.station_to_number.values()}
        for record in self._connections:
            if self._is_valid_connection(record):
                a = self.station_to_number[record["source"]]
                b = self.station_to_number[record["dest"]]
                adjacency[a].add(b)
                adjacency[b].add(a)
        components = []
        visited = set()
        for start in adjacency:
            if start in visited:
                continue
            component = []
            queue = deque([start])
            visited.add(start)
            while queue:
                node = queue.popleft()
                component.append(node)
                for nxt in adjacency[node]:
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            components.append(component)
        if len(components) > 1:
            sample = [self.number_to_station[c[0]] for c in components[:3]]
            errors.append(
                f"Network is disconnected: {len(components)} groups of stations "
                f"(e.g. {', '.join(sample)})"
            )
        return errors, warnings
