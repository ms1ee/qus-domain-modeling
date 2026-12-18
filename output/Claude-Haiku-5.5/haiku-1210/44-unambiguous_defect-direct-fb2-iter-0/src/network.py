"""
Subway network management: builds the graph from raw data and provides
station name standardization, data update operations and integrity checks.

Station numbers are assigned here (the Graph does not assign them).
"""

import unicodedata

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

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

# Plausible range of distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


class StationNotFoundError(ValueError):
    """Raised when a station name cannot be matched to an official station."""


def _validate_distance(distance):
    if isinstance(distance, bool):
        raise ValueError("distance must be a positive integer number of meters")
    try:
        value = int(distance)
    except (TypeError, ValueError):
        raise ValueError("distance must be a positive integer number of meters")
    if value != distance or value <= 0:
        raise ValueError("distance must be a positive integer number of meters")
    return value


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        station_to_number: dict mapping official station name to station number.
        number_to_station: list mapping station number to official station name.
        graph: Graph instance used by the path algorithms.
    """

    def __init__(self, data=None):
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
        self._stations = {}      # name -> list of line names
        self._connections = []   # list of dicts: source, dest, distance, line
        self._index = {}         # normalized name -> official name
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------------
    # Loading and graph construction
    # ------------------------------------------------------------------
    def _load(self, data):
        if not isinstance(data, dict):
            raise ValueError("subway data must be a JSON object")
        for item in data.get("stations", []):
            name = str(item["name"]).strip()
            if not name:
                raise ValueError("station name cannot be empty")
            self._stations.setdefault(name, [])
            self._add_lines_to(name, item.get("lines", []) or [])

        for item in data.get("connections", []):
            source = str(item["source"]).strip()
            dest = str(item["dest"]).strip()
            line = str(item["line"]).strip()
            distance = int(item["distance"])
            self._stations.setdefault(source, [])
            self._stations.setdefault(dest, [])
            self._connections.append({
                "source": source,
                "dest": dest,
                "distance": distance,
                "line": line,
            })

    def _add_lines_to(self, name, lines):
        current = self._stations[name]
        for line in lines:
            text = str(line).strip()
            if text and text not in current:
                current.append(text)

    def _rebuild(self):
        """Recreate station numbers, the graph and the name index."""
        self.station_to_number = {}
        self.number_to_station = []
        for name in self._stations:
            self.station_to_number[name] = len(self.number_to_station)
            self.number_to_station.append(name)

        graph = Graph()
        for name, number in self.station_to_number.items():
            graph.add_vertex(number)
            graph.set_station_lines(name, self._stations[name])
        for conn in self._connections:
            graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))
        self.graph = graph

        index = {}
        for name in self._stations:
            key = self.normalize_name(name)
            if key not in index:
                index[key] = name
        self._index = index

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @staticmethod
    def normalize_name(name):
        """Return a normalized key for station name matching.

        The key ignores case, whitespace, full-width characters and a trailing
        "station" or "站" suffix.
        """
        text = unicodedata.normalize("NFKC", str(name)).strip().lower()
        text = "".join(text.split())
        if text.endswith("station"):
            text = text[:-len("station")]
        if text.endswith("站"):
            text = text[:-1]
        return text

    def standardize_name(self, raw_name):
        """Return the official station name matching ``raw_name`` or None."""
        if raw_name is None:
            return None
        key = self.normalize_name(raw_name)
        if not key:
            return None
        return self._index.get(key)

    def has_station(self, name):
        """Return True if ``name`` is an exact official station name."""
        return name in self._stations

    def station_names(self):
        """Return a sorted list of official station names."""
        return sorted(self._stations)

    def get_station_lines(self, name):
        """Return the list of lines serving the station."""
        official = self._require(name)
        return list(self._stations[official])

    def lines(self):
        """Return a sorted list of all line names in the network."""
        names = set()
        for lines in self._stations.values():
            names.update(lines)
        for conn in self._connections:
            names.add(conn["line"])
        return sorted(names)

    def connections(self):
        """Return a copy of the connection records."""
        return [dict(conn) for conn in self._connections]

    def number_of(self, name):
        """Return the station number for an official station name."""
        return self.station_to_number[self._require(name)]

    def _require(self, name):
        official = self.standardize_name(name)
        if official is None:
            raise StationNotFoundError(f"station '{name}' does not exist")
        return official

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line made of consecutive stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line. Stations
                that do not exist yet are created.
            distances: Distances in meters between consecutive stations
                (length must be ``len(station_names) - 1``).

        Raises:
            ValueError: If the input is invalid or the line already exists.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name cannot be empty")
        if line in self.lines():
            raise ValueError(f"line '{line}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot contain duplicate stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        dists = [_validate_distance(d) for d in distances]

        for name in names:
            self._stations.setdefault(name, [])
            self._add_lines_to(name, [line])
        for a, b, d in zip(names, names[1:], dists):
            self._connections.append({"source": a, "dest": b, "distance": d, "line": line})
        self._rebuild()

    def update_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            str: The official name of the station after the update.
        """
        old = self._require(old_name)
        current = old
        if new_name is not None and str(new_name).strip():
            new = str(new_name).strip()
            if new != old:
                if new in self._stations:
                    raise ValueError(f"station '{new}' already exists")
                self._stations[new] = self._stations.pop(old)
                for conn in self._connections:
                    if conn["source"] == old:
                        conn["source"] = new
                    if conn["dest"] == old:
                        conn["dest"] = new
                current = new
        if lines is not None:
            self._stations[current] = []
            self._add_lines_to(current, lines)
        self._rebuild()
        return current

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations.

        Returns:
            int: Number of connection records updated.
        """
        src = self._require(source)
        dst = self._require(dest)
        value = _validate_distance(distance)
        count = 0
        for conn in self._connections:
            if {conn["source"], conn["dest"]} == {src, dst} and (line is None or conn["line"] == line):
                conn["distance"] = value
                count += 1
        if count == 0:
            raise ValueError(f"no direct connection between '{src}' and '{dst}'")
        self._rebuild()
        return count

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[str]: Issue messages prefixed with ``ERROR`` or ``WARNING``.
            An empty list means no issues were found.
        """
        issues = []
        if not self._stations:
            issues.append("ERROR: no stations loaded")

        # Coverage of main lines.
        for line in REQUIRED_MAIN_LINES:
            has_stations = any(line in lines for lines in self._stations.values())
            has_connections = any(c["line"] == line for c in self._connections)
            if not has_stations:
                issues.append(f"ERROR: main line '{line}' has no stations")
            elif not has_connections:
                issues.append(f"ERROR: main line '{line}' has no connections")

        # Connection integrity and distance accuracy.
        seen = {}
        for idx, conn in enumerate(self._connections):
            tag = f"connection #{idx} ({conn['source']} - {conn['dest']}, {conn['line']})"
            if conn["source"] == conn["dest"]:
                issues.append(f"ERROR: {tag} connects a station to itself")
            distance = conn["distance"]
            if not isinstance(distance, int) or distance <= 0:
                issues.append(f"ERROR: {tag} has an invalid distance {distance!r}")
            elif distance < MIN_PLAUSIBLE_DISTANCE or distance > MAX_PLAUSIBLE_DISTANCE:
                issues.append(f"WARNING: {tag} has a suspicious distance {distance} m")
            for end in (conn["source"], conn["dest"]):
                if end not in self._stations:
                    issues.append(f"ERROR: {tag} references missing station '{end}'")
                elif conn["line"] not in self._stations[end]:
                    issues.append(f"WARNING: station '{end}' does not list line '{conn['line']}'")
            key = (frozenset((conn["source"], conn["dest"])), conn["line"])
            if key in seen:
                issues.append(f"WARNING: {tag} duplicates connection #{seen[key]}")
            else:
                seen[key] = idx

        # Isolated stations.
        for name, number in self.station_to_number.items():
            if not self.graph.adj(number):
                issues.append(f"WARNING: station '{name}' has no connections")

        # Connectivity.
        visited = set()
        components = 0
        for vertex in self.graph.vertices():
            if vertex in visited:
                continue
            components += 1
            visited.add(vertex)
            stack = [vertex]
            while stack:
                current = stack.pop()
                for edge in self.graph.adj(current):
                    nxt = edge.other(current)
                    if nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
        if components > 1:
            issues.append(f"WARNING: network has {components} disconnected components")

        return issues

    def statistics(self):
        """Return a dict with basic network statistics."""
        return {
            "stations": len(self._stations),
            "connections": len(self._connections),
            "lines": len(self.lines()),
        }
