"""Subway network data management.

Holds the authoritative station / connection data, assigns station numbers,
builds the weighted graph (models.Graph), supports data updates and performs
data integrity checks.
"""

import re
from collections import deque

from models import Edge, Graph

# Representative stations of main lines used for the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "四惠东"],
    "Line 2": ["西直门", "东直门"],
    "Line 4": ["国家图书馆"],
    "Line 5": ["宋家庄"],
    "Line 6": ["海淀五路居"],
    "Line 8": ["鼓楼大街"],
    "Line 10": ["公主坟"],
    "Line 13": ["回龙观"],
    "Line 14": ["北京南站"],
    "Line 15": ["望京东"],
    "Changping Line": ["西二旗"],
    "Yizhuang Line": ["亦庄桥"],
    "Fangshan Line": ["郭公庄"],
    "Airport Line": ["T3航站楼"],
}

# Plausible range of adjacent-station distances in meters (warning outside it).
DISTANCE_WARN_MIN_M = 200
DISTANCE_WARN_MAX_M = 5000


def clean_name(value):
    """Normalize a name: collapse whitespace and strip. Returns None if empty/non-string."""
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def canonical_line(name):
    """Return a canonical key for a line name so that "Line 1", "1号线" and "line 1" match.

    Lines with a number and a "line"/"线"/"号" marker map to "line N";
    other names are lower-cased with normalized whitespace.
    """
    if not isinstance(name, str):
        return ""
    lowered = " ".join(name.strip().lower().split())
    match = re.search(r"\d+", lowered)
    if match and ("line" in lowered or "线" in lowered or "号" in lowered):
        return f"line {int(match.group())}"
    return lowered


class SubwayNetwork:
    """Subway network model with data management and graph construction."""

    def __init__(self, data):
        """Build the network from the parsed subway dataset.

        Args:
            data: dict with "stations" (list of {"name", "lines"}) and
                "connections" (list of {"source", "dest", "distance", "line"}).

        Raises:
            ValueError: If the top-level structure is invalid.
        """
        if not isinstance(data, dict):
            raise ValueError("subway data must be a JSON object")
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise ValueError("subway data must contain 'stations' and 'connections' lists")

        self._stations = {}      # station name -> list[str] of line names
        self._connections = []   # list of dicts: source, dest, distance, line
        self._load_issues = []   # problems found while loading (reported by check)
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()

        for entry in stations:
            if not isinstance(entry, dict):
                raise ValueError("each station entry must be an object")
            name = clean_name(entry.get("name"))
            if name is None:
                raise ValueError("station entry without a valid name")
            lines = entry.get("lines", [])
            if not isinstance(lines, list):
                raise ValueError(f"lines of station '{name}' must be a list")
            self._ensure_station(name)
            for line in lines:
                self._add_line_membership(name, line)

        for index, conn in enumerate(connections):
            self._load_connection(index, conn)

        self._rebuild()

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------
    def _ensure_station(self, name):
        if name not in self._stations:
            self._stations[name] = []

    def _add_line_membership(self, name, line):
        cleaned = clean_name(line)
        if cleaned is None:
            return
        existing = self._stations[name]
        key = canonical_line(cleaned)
        if all(canonical_line(item) != key for item in existing):
            existing.append(cleaned)

    def _load_connection(self, index, conn):
        """Validate and store one connection; invalid entries are recorded as issues."""
        if not isinstance(conn, dict):
            self._load_issues.append(f"connection #{index} is not an object")
            return
        src = clean_name(conn.get("source"))
        dst = clean_name(conn.get("dest"))
        line = clean_name(conn.get("line"))
        distance = conn.get("distance")
        if src is None or dst is None or line is None:
            self._load_issues.append(f"connection #{index} has a missing source, dest or line")
            return
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            self._load_issues.append(f"connection {src}-{dst} ({line}) has a non-numeric distance")
            return
        if src == dst:
            self._load_issues.append(f"connection {src}-{dst} ({line}) is a self-loop")
            return
        if distance <= 0:
            self._load_issues.append(f"connection {src}-{dst} ({line}) has a non-positive distance")
            return
        if src not in self._stations or dst not in self._stations:
            self._load_issues.append(
                f"connection {src}-{dst} ({line}) references a station not listed in stations")
        self._ensure_station(src)
        self._ensure_station(dst)
        self._connections.append({
            "source": src,
            "dest": dst,
            "distance": int(round(distance)),
            "line": line,
        })

    def _rebuild(self):
        """Reassign station numbers and rebuild the graph from the stored data."""
        self.station_to_number = {}
        self.number_to_station = {}
        for number, name in enumerate(self._stations, start=1):
            self.station_to_number[name] = number
            self.number_to_station[number] = name

        self.graph = Graph()
        for name, lines in self._stations.items():
            self.graph.set_station_lines(name, lines)
            self.graph.add_vertex(self.station_to_number[name])
        for conn in self._connections:
            self.graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))

    # ------------------------------------------------------------------
    # queries
    # ------------------------------------------------------------------
    def station_names(self):
        """Return all station names in numbering order."""
        return list(self._stations)

    def station_exists(self, name):
        """Return True if the exact station name exists."""
        return name in self._stations

    def standardize_station(self, name):
        """Map user input to an official station name.

        Tries the cleaned input, then the input with a trailing "站" added or removed.

        Returns:
            str or None: The official station name, or None if not found.
        """
        cleaned = clean_name(name)
        if cleaned is None:
            return None
        candidates = [cleaned]
        if cleaned.endswith("站"):
            candidates.append(cleaned[:-1])
        else:
            candidates.append(cleaned + "站")
        for candidate in candidates:
            if candidate in self._stations:
                return candidate
        return None

    def get_number(self, name):
        """Return the station number for a station name.

        Raises:
            KeyError: If the station does not exist.
        """
        return self.station_to_number[name]

    def get_name(self, number):
        """Return the station name for a station number.

        Raises:
            KeyError: If the number does not exist.
        """
        return self.number_to_station[number]

    def station_lines(self, name):
        """Return a copy of the list of lines serving a station."""
        return list(self._stations.get(name, []))

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self._stations.get(name, [])) > 1

    def line_names(self):
        """Return all known line names (display form, first-seen order)."""
        seen = {}
        for lines in self._stations.values():
            for line in lines:
                seen.setdefault(canonical_line(line), line)
        for conn in self._connections:
            seen.setdefault(canonical_line(conn["line"]), conn["line"])
        return list(seen.values())

    def resolve_line(self, query):
        """Return the known line name matching ``query`` (e.g. "Line 1" or "1号线"), or None."""
        key = canonical_line(clean_name(query) or "")
        if not key:
            return None
        for line in self.line_names():
            if canonical_line(line) == key:
                return line
        return None

    def line_station_names(self, line):
        """Return station names served by ``line`` in first-seen order."""
        key = canonical_line(line)
        result = []
        for conn in self._connections:
            if canonical_line(conn["line"]) != key:
                continue
            for name in (conn["source"], conn["dest"]):
                if name not in result:
                    result.append(name)
        return result

    # ------------------------------------------------------------------
    # data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of at least two station names. Unknown
                stations are created; known ones gain the new line.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: On invalid or duplicate input.
        """
        cleaned_line = clean_name(line_name)
        if cleaned_line is None:
            raise ValueError("line name must be a non-empty string")
        if self.resolve_line(cleaned_line) is not None:
            raise ValueError(f"line '{cleaned_line}' already exists")
        names = [clean_name(n) for n in station_names]
        if len(names) < 2 or any(n is None for n in names):
            raise ValueError("a line needs at least two valid station names")
        if len(set(names)) != len(names):
            raise ValueError("station names on a line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, int) or d <= 0:
                raise ValueError("distances must be positive integers (meters)")

        for name in names:
            self._ensure_station(name)
            self._add_line_membership(name, cleaned_line)
        for i, d in enumerate(distances):
            self._connections.append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": d,
                "line": cleaned_line,
            })
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            KeyError: If ``old_name`` does not exist.
            ValueError: If ``new_name`` is invalid or already used.
        """
        if old_name not in self._stations:
            raise KeyError(old_name)
        target = old_name
        if new_name is not None:
            cleaned = clean_name(new_name)
            if cleaned is None:
                raise ValueError("new station name must be a non-empty string")
            if cleaned != old_name and cleaned in self._stations:
                raise ValueError(f"station '{cleaned}' already exists")
            target = cleaned

        if lines is not None:
            if not isinstance(lines, list):
                raise ValueError("lines must be a list")
            new_lines = []
            for line in lines:
                cleaned_line = clean_name(line)
                if cleaned_line is not None and all(
                        canonical_line(x) != canonical_line(cleaned_line) for x in new_lines):
                    new_lines.append(cleaned_line)
        else:
            new_lines = self._stations[old_name]

        rebuilt = {}
        for name, existing in self._stations.items():
            if name == old_name:
                rebuilt[target] = list(new_lines)
            else:
                rebuilt[name] = existing
        self._stations = rebuilt
        for conn in self._connections:
            if conn["source"] == old_name:
                conn["source"] = target
            if conn["dest"] == old_name:
                conn["dest"] = target
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two adjacent stations.

        Args:
            source, dest: Station names of the connection (order does not matter).
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict the update to one line.

        Returns:
            int: Number of connections updated.

        Raises:
            ValueError: If the distance is invalid.
            KeyError: If no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (meters)")
        line_key = canonical_line(line) if line is not None else None
        pair = {source, dest}
        count = 0
        for conn in self._connections:
            if {conn["source"], conn["dest"]} != pair:
                continue
            if line_key is not None and canonical_line(conn["line"]) != line_key:
                continue
            conn["distance"] = distance
            count += 1
        if count == 0:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        self._rebuild()
        return count

    # ------------------------------------------------------------------
    # integrity checks
    # ------------------------------------------------------------------
    def _count_components(self):
        """Count connected components of the graph using BFS."""
        seen = set()
        components = 0
        for vertex in self.graph.vertices():
            if vertex in seen:
                continue
            components += 1
            seen.add(vertex)
            queue = deque([vertex])
            while queue:
                current = queue.popleft()
                for edge in self.graph.neighbors(current):
                    nxt = edge.other(current)
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
        return components

    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            dict: {"errors": [...], "warnings": [...], "info": [...]} with
            human-readable messages. Errors indicate data that is wrong or
            unusable; warnings indicate suspicious or incomplete data.
        """
        errors = list(self._load_issues)
        warnings = []
        info = []

        # 1. Station coverage of main lines
        for line, representatives in REPRESENTATIVE_STATIONS.items():
            if self.resolve_line(line) is None:
                warnings.append(f"main line '{line}' is not present in the network data")
            for name in representatives:
                if name not in self._stations:
                    warnings.append(f"representative station '{name}' of {line} is missing")

        # 2. Connection integrity
        seen_keys = set()
        for conn in self._connections:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            label = f"{src}-{dst} ({line})"
            if src not in self._stations or dst not in self._stations:
                errors.append(f"connection {label} references an unknown station")
                continue
            line_key = canonical_line(line)
            for end in (src, dst):
                lines_at_end = {canonical_line(x) for x in self._stations[end]}
                if line_key not in lines_at_end:
                    errors.append(f"station '{end}' is not registered on line '{line}' "
                                  f"(connection {label})")
            key = (frozenset((src, dst)), line_key)
            if key in seen_keys:
                warnings.append(f"duplicate connection {label}")
            seen_keys.add(key)

            # 3. Distance accuracy
            distance = conn["distance"]
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                errors.append(f"connection {label} has an invalid distance {distance!r}")
            elif distance < DISTANCE_WARN_MIN_M or distance > DISTANCE_WARN_MAX_M:
                warnings.append(f"connection {label} distance {distance} m is outside the "
                                f"expected range {DISTANCE_WARN_MIN_M}-{DISTANCE_WARN_MAX_M} m")

        connected_names = set()
        for conn in self._connections:
            connected_names.add(conn["source"])
            connected_names.add(conn["dest"])
        for name in self._stations:
            if name not in connected_names:
                warnings.append(f"station '{name}' has no connections")

        components = self._count_components() if self.graph.vertex_count else 0
        if components > 1:
            warnings.append(f"network is split into {components} disconnected components")

        info.append(f"{len(self._stations)} stations, {len(self._connections)} connections, "
                    f"{len(self.line_names())} lines")
        return {"errors": errors, "warnings": warnings, "info": info}
