"""Subway network management.

SubwayNetwork owns the raw dataset (stations, lines, connections), builds the
weighted undirected Graph with integer station numbers, provides standardized
name lookups, data update operations and integrity checks.
"""

import re
from collections import OrderedDict

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be represented in the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible distance range between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 6000


def normalize_name(name):
    """Normalize a station name for loose matching.

    Removes all whitespace, lowercases, and strips a trailing Chinese
    "站" (station) suffix.
    """
    text = re.sub(r"\s+", "", str(name)).lower()
    if text.endswith("站"):
        text = text[:-1]
    return text


def _normalize_line(name):
    return re.sub(r"\s+", "", str(name)).lower()


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _unique(items):
    return list(dict.fromkeys(items))


class SubwayNetwork:
    """Subway network model built from the dataset dictionary.

    Args:
        data: Dict with "stations" and "connections" lists (see data_loader).

    Attributes:
        graph: Graph with integer station numbers as vertices.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        load_warnings: list of warnings produced while loading the data.
    """

    def __init__(self, data):
        if not isinstance(data, dict):
            raise TypeError("network data must be a dict")
        self.load_warnings = []
        self._stations = OrderedDict()   # name -> list of lines
        self._connections = []           # list of dicts (source, dest, distance, line)

        for entry in data.get("stations", []):
            if not isinstance(entry, dict):
                self.load_warnings.append("station entry is not an object; skipped")
                continue
            name = str(entry.get("name", "")).strip()
            if not name:
                self.load_warnings.append("station entry without a name; skipped")
                continue
            raw_lines = entry.get("lines", [])
            if not isinstance(raw_lines, list):
                raw_lines = []
            lines = [str(line).strip() for line in raw_lines if str(line).strip()]
            if name in self._stations:
                self._stations[name] = _unique(self._stations[name] + lines)
                self.load_warnings.append(f"station '{name}' listed more than once; lines merged")
            else:
                self._stations[name] = _unique(lines)

        for index, conn in enumerate(data.get("connections", [])):
            if not isinstance(conn, dict):
                self.load_warnings.append(f"connection #{index + 1} is not an object; skipped")
                continue
            try:
                src = str(conn["source"]).strip()
                dst = str(conn["dest"]).strip()
                distance = conn["distance"]
                line = str(conn["line"]).strip()
            except KeyError as exc:
                self.load_warnings.append(f"connection #{index + 1} misses field {exc}; skipped")
                continue
            for name in (src, dst):
                if name not in self._stations:
                    self._stations[name] = []
                    self.load_warnings.append(
                        f"station '{name}' is used by a connection but not listed; added automatically"
                    )
            self._connections.append({"source": src, "dest": dst,
                                      "distance": distance, "line": line})

        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._name_index = {}
        self._rebuild()

    @classmethod
    def from_file(cls, path=DATA_FILE_PATH):
        """Create a network by loading the dataset file at ``path``."""
        return cls(load_subway_data(path))

    # ----- graph construction ------------------------------------------
    def _rebuild(self):
        """(Re)build the graph, station numbering and name index."""
        graph = Graph()
        s2n = {}
        n2s = {}
        for number, name in enumerate(self._stations):
            s2n[name] = number
            n2s[number] = name
            graph.add_node(number)
            graph.set_station_lines(name, self._stations[name])

        for conn in self._connections:
            graph.set_station_lines(conn["source"], [conn["line"]])
            graph.set_station_lines(conn["dest"], [conn["line"]])

        for conn in self._connections:
            distance = conn["distance"]
            if not _is_number(distance) or distance <= 0:
                continue
            if conn["source"] == conn["dest"]:
                continue
            graph.add_edge(Edge(s2n[conn["source"]], s2n[conn["dest"]], distance, conn["line"]))

        self.graph = graph
        self.station_to_number = s2n
        self.number_to_station = n2s
        self._name_index = {normalize_name(name): name for name in self._stations
                            if normalize_name(name)}

    # ----- lookups -------------------------------------------------------
    def resolve_station(self, name):
        """Return the official station name matching ``name``, or None.

        Matching ignores whitespace, case and a trailing "站" suffix.
        """
        if name is None:
            return None
        text = str(name).strip()
        if text in self._stations:
            return text
        key = normalize_name(text)
        if not key:
            return None
        return self._name_index.get(key)

    def resolve_line(self, name):
        """Return the official line name matching ``name`` (case/space-insensitive), or None."""
        if name is None:
            return None
        key = _normalize_line(name)
        for line in self.lines():
            if _normalize_line(line) == key:
                return line
        return None

    def station_names(self):
        """Return the sorted list of official station names."""
        return sorted(self._stations.keys())

    def lines(self):
        """Return the sorted list of all line names in the network."""
        all_lines = set()
        for line_list in self.graph.station_lines.values():
            all_lines.update(line_list)
        for conn in self._connections:
            if conn["line"]:
                all_lines.add(conn["line"])
        return sorted(all_lines)

    def get_station_lines(self, name):
        """Return the lines serving a station (by official name)."""
        return list(self.graph.station_lines.get(name, []))

    def stations_on_line(self, line):
        """Return the official names of stations served by ``line``."""
        canonical = self.resolve_line(line)
        if canonical is None:
            return []
        return [name for name, lines in self.graph.station_lines.items() if canonical in lines]

    def get_connections(self):
        """Return a copy of the connection records."""
        return [dict(conn) for conn in self._connections]

    # ----- data update mechanisms -----------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line described by an ordered list of stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (existing or new).
            distances: Distances in meters between consecutive stations
                (length = len(station_names) - 1).

        Raises:
            ValueError: If the input is invalid.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name must not be empty")
        if self.resolve_line(line) is not None:
            raise ValueError(f"line '{line}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("station names must not be empty")
        if len({normalize_name(n) for n in names}) != len(names):
            raise ValueError("a line must not contain the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for distance in distances:
            if not _is_number(distance) or distance <= 0:
                raise ValueError(f"invalid distance {distance!r}; must be a positive number")

        canonical = [self.resolve_station(n) or n for n in names]
        for name in canonical:
            if name in self._stations:
                self._stations[name] = _unique(self._stations[name] + [line])
            else:
                self._stations[name] = [line]
        for i, distance in enumerate(distances):
            self._connections.append({"source": canonical[i], "dest": canonical[i + 1],
                                      "distance": distance, "line": line})
        self._rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station: rename it and/or replace its line affiliation.

        Raises:
            ValueError: If the station does not exist or the update is invalid.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise ValueError(f"station '{name}' does not exist")

        if new_name is not None:
            new = str(new_name).strip()
            if not new:
                raise ValueError("new station name must not be empty")
            if new != canonical and self.resolve_station(new) is not None:
                raise ValueError(f"station '{new}' already exists")
            renamed = OrderedDict()
            for key, value in self._stations.items():
                renamed[new if key == canonical else key] = value
            self._stations = renamed
            for conn in self._connections:
                if conn["source"] == canonical:
                    conn["source"] = new
                if conn["dest"] == canonical:
                    conn["dest"] = new
            canonical = new

        if lines is not None:
            new_lines = _unique([str(line).strip() for line in lines if str(line).strip()])
            if not new_lines:
                raise ValueError("a station must belong to at least one line")
            self._stations[canonical] = new_lines

        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations.

        Args:
            source: Name of one station.
            dest: Name of the adjacent station.
            distance: New distance in meters (positive number).
            line: Optional line name to restrict which connection is updated.

        Returns:
            int: Number of connection records updated.

        Raises:
            ValueError: If the stations or connection do not exist, or the distance is invalid.
        """
        src = self.resolve_station(source)
        dst = self.resolve_station(dest)
        if src is None:
            raise ValueError(f"station '{source}' does not exist")
        if dst is None:
            raise ValueError(f"station '{dest}' does not exist")
        if not _is_number(distance) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        line_canonical = None
        if line is not None:
            line_canonical = self.resolve_line(line)
            if line_canonical is None:
                raise ValueError(f"line '{line}' does not exist")

        matched = [conn for conn in self._connections
                   if {conn["source"], conn["dest"]} == {src, dst}
                   and (line_canonical is None or conn["line"] == line_canonical)]
        if not matched:
            raise ValueError(f"no connection between '{src}' and '{dst}' found")
        for conn in matched:
            conn["distance"] = distance
        self._rebuild()
        return len(matched)

    # ----- integrity checks ------------------------------------------------
    def _count_components(self, line):
        """Count connected components formed by the connections of one line."""
        adjacency = {}
        for conn in self._connections:
            if conn["line"] != line:
                continue
            adjacency.setdefault(conn["source"], set()).add(conn["dest"])
            adjacency.setdefault(conn["dest"], set()).add(conn["source"])
        seen = set()
        components = 0
        for node in adjacency:
            if node in seen:
                continue
            components += 1
            seen.add(node)
            stack = [node]
            while stack:
                current = stack.pop()
                for neighbour in adjacency[current]:
                    if neighbour not in seen:
                        seen.add(neighbour)
                        stack.append(neighbour)
        return components

    def check_integrity(self):
        """Run data integrity checks.

        Checks station coverage of main lines, connection validity (existence,
        self-loops, duplicates), distance accuracy (positive and plausible),
        station line affiliation, and per-line connectivity.

        Returns:
            dict: {"errors": [str], "warnings": [str]}
        """
        errors = []
        warnings = list(self.load_warnings)

        # 1. Coverage of representative main lines.
        for required in REQUIRED_MAIN_LINES:
            canonical = self.resolve_line(required)
            if canonical is None:
                errors.append(f"main line '{required}' is missing from the network data")
            elif len(self.stations_on_line(canonical)) < 2:
                errors.append(f"main line '{required}' has fewer than 2 stations")

        # 2 & 3. Connection validity and distance accuracy.
        seen_pairs = {}
        degree = {name: 0 for name in self._stations}
        for index, conn in enumerate(self._connections):
            label = f"connection #{index + 1} ({conn['source']} - {conn['dest']}, {conn['line']})"
            src, dst = conn["source"], conn["dest"]
            if src not in self._stations or dst not in self._stations:
                errors.append(f"{label} references an unknown station")
            if src == dst:
                errors.append(f"{label} is a self-loop")
            else:
                degree[src] = degree.get(src, 0) + 1
                degree[dst] = degree.get(dst, 0) + 1
            if not conn["line"]:
                errors.append(f"{label} has no line name")
            distance = conn["distance"]
            if not _is_number(distance):
                errors.append(f"{label} has a non-numeric distance")
            elif distance <= 0:
                errors.append(f"{label} has a non-positive distance {distance}")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M):
                warnings.append(f"{label} has an implausible distance {distance} m")
            key = (frozenset((src, dst)), conn["line"])
            if key in seen_pairs:
                warnings.append(f"{label} duplicates connection #{seen_pairs[key] + 1}")
            else:
                seen_pairs[key] = index

        # 4. Station affiliation and isolation.
        for name in self._stations:
            if not self.graph.station_lines.get(name):
                warnings.append(f"station '{name}' has no line affiliation")
            if degree.get(name, 0) == 0:
                warnings.append(f"station '{name}' is not connected to any other station")

        # 5. Per-line connectivity.
        all_lines = set()
        for conn in self._connections:
            if conn["line"]:
                all_lines.add(conn["line"])
        for line in sorted(all_lines):
            components = self._count_components(line)
            if components > 1:
                warnings.append(f"line '{line}' is split into {components} disconnected segments")

        return {"errors": errors, "warnings": warnings}
