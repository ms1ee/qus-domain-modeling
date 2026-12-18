"""Subway network data management.

Responsibilities:
    * Build the graph model (``Graph``) from the raw JSON dataset, assigning
      station numbers and maintaining the ``station_to_number`` mapping.
    * Standardise user-entered station names against official names.
    * Update data: add lines, modify stations, update distances.
    * Run data integrity checks (coverage, connectivity, distance accuracy).
"""

import copy
from collections import defaultdict, deque

from .models import Edge, Graph

REPRESENTATIVE_LINES = [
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

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


def _normalize_key(name):
    """Normalise a station name for lookup (whitespace and case insensitive)."""
    return " ".join(str(name).split()).lower()


def _validate_distance(distance):
    """Ensure a distance is a positive integer number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
        raise ValueError("distance must be a positive integer (meters)")
    return distance


class SubwayNetwork:
    """In-memory subway network built from the dataset.

    Attributes:
        data: Deep copy of the dataset dictionary (source of truth for edits).
        station_to_number: Mapping of station name to station number.
        number_to_name: Mapping of station number to station name.
        graph: The ``Graph`` model of the network.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise TypeError("network data must be a dictionary")
        self.data = copy.deepcopy(data)
        self.data.setdefault("stations", [])
        self.data.setdefault("connections", [])
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        self._exact_index = {}
        self._alias_index = {}
        self._rebuild()

    # ----- model construction ------------------------------------------------
    def _rebuild(self):
        """Rebuild the graph and all indexes from ``self.data``."""
        station_lines = {}
        for entry in self.data["stations"]:
            name = entry["name"]
            lines = station_lines.setdefault(name, [])
            for line in entry.get("lines", []):
                if line not in lines:
                    lines.append(line)

        for conn in self.data["connections"]:
            for end in (conn["source"], conn["dest"]):
                station_lines.setdefault(end, [])
            for end in (conn["source"], conn["dest"]):
                if conn["line"] not in station_lines[end]:
                    station_lines[end].append(conn["line"])

        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()
        for name, lines in station_lines.items():
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.set_station_lines(name, lines)
            self.graph.add_vertex(number)

        for conn in self.data["connections"]:
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )
        self._build_name_index()

    def _build_name_index(self):
        """Create lookup tables for name standardisation."""
        self._exact_index = {}
        self._alias_index = {}
        for name in self.station_to_number:
            key = _normalize_key(name)
            self._exact_index[key] = name
            if key.endswith("站") and len(key) > 1:
                alias = key[:-1].strip()
            else:
                alias = key + "站"
            if alias:
                self._alias_index.setdefault(alias, name)

    # ----- name handling -----------------------------------------------------
    def standardize_name(self, raw_name):
        """Map user input to an official station name.

        Exact (case- and whitespace-insensitive) matches are preferred, then
        matches that differ only by the trailing character '站'.

        Returns:
            str or None: The official station name, or None if not found.
        """
        if not isinstance(raw_name, str):
            return None
        key = _normalize_key(raw_name)
        if not key:
            return None
        if key in self._exact_index:
            return self._exact_index[key]
        if key in self._alias_index:
            return self._alias_index[key]
        return None

    def get_number(self, name):
        """Return the station number for an official station name."""
        if name not in self.station_to_number:
            raise KeyError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def station_names(self):
        """Return all official station names."""
        return list(self.station_to_number)

    def all_lines(self):
        """Return a sorted list of all line names in the connection data."""
        return sorted({conn["line"] for conn in self.data["connections"]})

    def _require_station(self, name):
        """Resolve a name to an official name or raise KeyError."""
        resolved = self.standardize_name(name)
        if resolved is None:
            raise KeyError(f"Station '{name}' does not exist")
        return resolved

    def _find_station_entry(self, name):
        """Return the ``stations`` entry for ``name`` or None."""
        for entry in self.data["stations"]:
            if entry["name"] == name:
                return entry
        return None

    # ----- data updates ------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered list of stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered station names along the line.
            distances: Distances (meters) between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")

        names = []
        for raw in station_names:
            resolved = self.standardize_name(raw)
            names.append(resolved if resolved is not None else " ".join(str(raw).split()))
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot contain the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        distances = [_validate_distance(d) for d in distances]

        for name in names:
            entry = self._find_station_entry(name)
            if entry is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry.setdefault("lines", []):
                entry["lines"].append(line_name)

        for (src, dst), dist in zip(zip(names, names[1:]), distances):
            self.data["connections"].append(
                {"source": src, "dest": dst, "distance": dist, "line": line_name}
            )
        self._rebuild()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used by another station.
        """
        current = self._require_station(name)
        target = current

        if new_name is not None:
            new_name = " ".join(str(new_name).split())
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name != current:
                if new_name in self.station_to_number:
                    raise ValueError(f"Station '{new_name}' already exists")
                target = new_name
                for entry in self.data["stations"]:
                    if entry["name"] == current:
                        entry["name"] = new_name
                for conn in self.data["connections"]:
                    if conn["source"] == current:
                        conn["source"] = new_name
                    if conn["dest"] == current:
                        conn["dest"] = new_name

        if lines is not None:
            entry = self._find_station_entry(target)
            if entry is None:
                entry = {"name": target, "lines": []}
                self.data["stations"].append(entry)
            entry["lines"] = [str(line) for line in lines]

        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations.

        Args:
            source: One station name.
            dest: The adjacent station name.
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict which connection is updated.

        Returns:
            int: Number of connections updated.

        Raises:
            KeyError: If a station or the connection does not exist.
            ValueError: If the distance is invalid.
        """
        distance = _validate_distance(distance)
        src = self._require_station(source)
        dst = self._require_station(dest)
        pair = {src, dst}

        matches = [
            conn
            for conn in self.data["connections"]
            if {conn["source"], conn["dest"]} == pair and (line is None or conn["line"] == line)
        ]
        if not matches:
            raise KeyError(f"No connection between '{src}' and '{dst}'")
        for conn in matches:
            conn["distance"] = distance
        self._rebuild()
        return len(matches)

    def to_dict(self):
        """Return a deep copy of the current dataset."""
        return copy.deepcopy(self.data)


def check_data_integrity(data):
    """Run integrity checks on the raw dataset.

    Checks performed:
        * Coverage: representative main lines appear in the connection data.
        * Connectivity: every station is reachable from every other station.
        * Consistency: connection endpoints are defined stations and station
          line lists include the connection's line.
        * Accuracy: distances are positive integers within a plausible range.

    Returns:
        dict: {"errors": [...], "warnings": [...], "station_count": int,
               "connection_count": int, "line_count": int}
    """
    errors = []
    warnings = []
    stations = data.get("stations", []) or []
    connections = data.get("connections", []) or []

    if not stations:
        errors.append("No station data found.")
    if not connections:
        errors.append("No connection data found.")

    station_lines = {}
    for entry in stations:
        name = entry.get("name")
        if not name:
            errors.append("A station entry has no name.")
            continue
        if name in station_lines:
            warnings.append(f"Duplicate station entry: '{name}'")
        station_lines.setdefault(name, set()).update(entry.get("lines", []) or [])
        if not entry.get("lines"):
            warnings.append(f"Station '{name}' has no line information.")

    all_lines = set()
    seen = set()
    adjacency = defaultdict(set)

    for index, conn in enumerate(connections):
        label = f"connection #{index}"
        src = conn.get("source")
        dst = conn.get("dest")
        dist = conn.get("distance")
        line = conn.get("line")

        if not src or not dst or not line:
            errors.append(f"{label}: missing source, dest, or line.")
            continue

        for end in (src, dst):
            if end not in station_lines:
                errors.append(f"{label}: station '{end}' is not defined in stations.")
        if src == dst:
            errors.append(f"{label}: a station cannot connect to itself ('{src}').")

        if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
            errors.append(f"{label}: distance must be a positive integer, got {dist!r}.")
        elif not (MIN_REASONABLE_DISTANCE_M <= dist <= MAX_REASONABLE_DISTANCE_M):
            warnings.append(
                f"{label}: distance {dist} m between '{src}' and '{dst}' is outside the "
                f"typical range [{MIN_REASONABLE_DISTANCE_M}, {MAX_REASONABLE_DISTANCE_M}] m."
            )

        key = (frozenset((src, dst)), line)
        if key in seen:
            warnings.append(f"{label}: duplicate connection '{src}' - '{dst}' on '{line}'.")
        seen.add(key)

        all_lines.add(line)
        for end in (src, dst):
            if end in station_lines and line not in station_lines[end]:
                warnings.append(f"Station '{end}' is not listed as belonging to '{line}'.")

        adjacency[src].add(dst)
        adjacency[dst].add(src)

    for line in REPRESENTATIVE_LINES:
        if line not in all_lines:
            warnings.append(f"Representative line '{line}' is not covered by the connection data.")

    if station_lines:
        start = next(iter(station_lines))
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in adjacency.get(current, ()):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        unreachable = sorted(set(station_lines) - visited)
        for name in unreachable:
            warnings.append(f"Station '{name}' is not connected to the main network.")

    return {
        "errors": errors,
        "warnings": warnings,
        "station_count": len(station_lines),
        "connection_count": len(connections),
        "line_count": len(all_lines),
    }
