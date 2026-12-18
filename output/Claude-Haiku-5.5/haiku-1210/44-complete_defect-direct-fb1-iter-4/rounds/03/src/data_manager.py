"""Management of the Beijing Subway network data.

Provides loading into graph form, station lookup with name standardization,
data update operations (new lines, station line changes, distance updates),
and data integrity checks.
"""

import copy
import difflib
import json
from collections import deque

try:
    from data_loader import DATA_FILE_PATH, load_subway_data
    from models import Edge, Graph
except ImportError:  # imported as part of the 'src' package
    from src.data_loader import DATA_FILE_PATH, load_subway_data
    from src.models import Edge, Graph

# Main lines that must be present in the dataset.
REQUIRED_LINES = [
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

# Distances (meters) outside this range are reported as suspicious.
PLAUSIBLE_MIN_DISTANCE = 100
PLAUSIBLE_MAX_DISTANCE = 5000


def _normalize(name):
    """Collapse whitespace and strip a station or line name."""
    return " ".join(str(name).split())


def _unique(items):
    """Return items with duplicates removed, preserving order."""
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _is_valid_distance(value):
    """A valid distance is a positive, non-boolean number."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value > 0
    )


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


class IntegrityReport:
    """Result of a data integrity check.

    Attributes:
        errors: List of error messages (data is unusable for some queries).
        warnings: List of warning messages (suspicious but not fatal).
    """

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def ok(self):
        return not self.errors


def format_integrity_report(report):
    """Render an IntegrityReport as human-readable text."""
    out = ["Beijing Subway data integrity check", "=" * 40]
    out.append(f"Errors ({len(report.errors)}):")
    if report.errors:
        out.extend(f"  - {msg}" for msg in report.errors)
    else:
        out.append("  none")
    out.append(f"Warnings ({len(report.warnings)}):")
    if report.warnings:
        out.extend(f"  - {msg}" for msg in report.warnings)
    else:
        out.append("  none")
    out.append("Result: PASSED" if report.ok else "Result: FAILED")
    return "\n".join(out)


class SubwayDataManager:
    """Holds the subway network and builds the weighted graph from it.

    Attributes:
        stations: dict mapping station name to its list of lines.
        connections: list of dicts with keys source, dest, distance, line.
        station_to_number: dict mapping station name to station number.
        number_to_station: dict mapping station number to station name.
        graph: The weighted undirected Graph built from the data.
    """

    def __init__(self, data=None, path=None):
        raw = copy.deepcopy(data) if data is not None else load_subway_data(path or DATA_FILE_PATH)
        self.stations = {}
        self.connections = []
        self._declared_stations = set()
        self._load(raw)
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.build_graph()

    # ------------------------------------------------------------------ loading
    def _load(self, raw):
        for st in raw.get("stations", []):
            name = _normalize(st["name"])
            lines = [_normalize(line) for line in st.get("lines", [])]
            self._declared_stations.add(name)
            if name in self.stations:
                self.stations[name] = _unique(self.stations[name] + lines)
            else:
                self.stations[name] = _unique(lines)

        for conn in raw.get("connections", []):
            src = _normalize(conn["source"])
            dst = _normalize(conn["dest"])
            line = _normalize(conn["line"])
            self.connections.append(
                {"source": src, "dest": dst, "distance": conn["distance"], "line": line}
            )
            # Connection endpoints missing from the station list are added implicitly.
            for endpoint in (src, dst):
                if endpoint not in self.stations:
                    self.stations[endpoint] = [line]

    def build_graph(self):
        """(Re)build the graph, station numbering and mappings from current data."""
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}

        for name, lines in self.stations.items():
            self._assign_number(name)
            self.graph.set_station_lines(name, lines)

        for conn in self.connections:
            if not _is_valid_distance(conn["distance"]):
                continue  # reported by check_integrity
            src = self.station_to_number[conn["source"]]
            dst = self.station_to_number[conn["dest"]]
            distance = int(conn["distance"])
            self.graph.add_edge(Edge(src, dst, distance, conn["line"]))

    def _assign_number(self, name):
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_node(number)
        return self.station_to_number[name]

    # ------------------------------------------------------------------ queries
    def station_names(self):
        return sorted(self.stations)

    def has_station(self, name):
        return _normalize(name) in self.stations

    def resolve_station(self, name):
        """Map user input to the official station name.

        Exact matches win; otherwise a unique case-insensitive match is used.

        Returns:
            str or None: The canonical station name, or None if not found.
        """
        normalized = _normalize(name)
        if normalized in self.stations:
            return normalized
        folded = normalized.casefold()
        matches = [s for s in self.stations if s.casefold() == folded]
        if len(matches) == 1:
            return matches[0]
        return None

    def suggest_stations(self, name, limit=3):
        """Return up to ``limit`` station names similar to ``name``."""
        return difflib.get_close_matches(_normalize(name), self.station_names(), n=limit, cutoff=0.4)

    def get_station_number(self, name):
        canonical = self.resolve_station(name)
        if canonical is None:
            raise KeyError(f"unknown station: {name!r}")
        return self.station_to_number[canonical]

    def lines(self):
        """Return all line names in order of first appearance."""
        result = []
        for station_lines in self.stations.values():
            for line in station_lines:
                if line not in result:
                    result.append(line)
        for conn in self.connections:
            if conn["line"] not in result:
                result.append(conn["line"])
        return result

    def stations_on_line(self, line):
        return sorted(name for name, lines in self.stations.items() if line in lines)

    def transfer_stations(self):
        """Return stations served by more than one line."""
        return sorted(name for name, lines in self.stations.items() if len(lines) > 1)

    # ------------------------------------------------------------------ updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line through the given ordered stations.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered station names (at least two). Unknown names
                create new stations.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = _normalize(line_name)
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.lines():
            raise ValueError(f"line {line_name!r} already exists")
        names = [_normalize(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot list the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for d in distances:
            if not _is_valid_distance(d):
                raise ValueError(f"invalid distance: {d!r}")

        canonical = []
        for name in names:
            found = self.resolve_station(name)
            if found is None:
                self.stations[name] = []
                found = name
            canonical.append(found)

        for name in canonical:
            self.stations[name] = _unique(self.stations[name] + [line_name])

        for i, distance in enumerate(distances):
            self.connections.append(
                {
                    "source": canonical[i],
                    "dest": canonical[i + 1],
                    "distance": distance,
                    "line": line_name,
                }
            )
        self.build_graph()

    def update_station_lines(self, station_name, lines):
        """Replace the set of lines serving an existing station.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If no lines are given.
        """
        canonical = self.resolve_station(station_name)
        if canonical is None:
            raise KeyError(f"unknown station: {station_name!r}")
        new_lines = _unique(_normalize(line) for line in lines)
        if not new_lines:
            raise ValueError("a station must be served by at least one line")
        self.stations[canonical] = new_lines
        self.build_graph()

    def update_distance(self, source, dest, distance):
        """Update the distance of every connection between two adjacent stations.

        Raises:
            KeyError: If no connection exists between the stations.
            ValueError: If the distance is invalid.
        """
        src = self.resolve_station(source)
        dst = self.resolve_station(dest)
        if src is None or dst is None:
            raise KeyError("unknown station in distance update")
        if not _is_valid_distance(distance):
            raise ValueError(f"invalid distance: {distance!r}")
        matched = 0
        for conn in self.connections:
            if {conn["source"], conn["dest"]} == {src, dst}:
                conn["distance"] = distance
                matched += 1
        if matched == 0:
            raise KeyError(f"no connection between {src!r} and {dst!r}")
        self.build_graph()

    def to_dict(self):
        """Return the current dataset in the JSON structure of subway_data.json."""
        return {
            "stations": [{"name": n, "lines": list(l)} for n, l in self.stations.items()],
            "connections": [dict(c) for c in self.connections],
        }

    def save(self, path):
        """Write the current dataset to a JSON file."""
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)

    # ------------------------------------------------------------------ checks
    def _connected_components(self):
        seen = set()
        components = []
        for node in self.graph.nodes():
            if node in seen:
                continue
            seen.add(node)
            queue = deque([node])
            members = []
            while queue:
                current = queue.popleft()
                members.append(self.number_to_station[current])
                for edge in self.graph.adjacent(current):
                    nb = edge.other(current)
                    if nb not in seen:
                        seen.add(nb)
                        queue.append(nb)
            components.append(sorted(members))
        return components

    def check_integrity(self):
        """Run coverage, connection and distance checks.

        Returns:
            IntegrityReport: Errors and warnings found in the dataset.
        """
        report = IntegrityReport()

        # Coverage of main lines.
        if not self.stations:
            report.errors.append("dataset contains no stations")
        present = set(self.lines())
        for line in REQUIRED_LINES:
            if line not in present:
                report.errors.append(f"required line '{line}' is missing from the dataset")
            elif len(self.stations_on_line(line)) < 2:
                report.warnings.append(f"line '{line}' has fewer than 2 stations")
        for name in self.stations:
            if name not in self._declared_stations:
                report.warnings.append(f"station '{name}' appears only in connections")

        # Connection integrity.
        for conn in self.connections:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            if src == dst:
                report.errors.append(f"connection on line '{line}' is a self-loop at '{src}'")
            for endpoint in (src, dst):
                if line not in self.stations.get(endpoint, []):
                    report.warnings.append(
                        f"connection {src} - {dst} uses line '{line}' "
                        f"which is not listed for station '{endpoint}'"
                    )

        components = self._connected_components()
        if len(components) > 1:
            report.warnings.append(f"network has {len(components)} disconnected groups of stations")
        for comp in components:
            if len(comp) == 1:
                report.warnings.append(f"station '{comp[0]}' has no connections")

        # Distance accuracy.
        pair_distances = {}
        for conn in self.connections:
            d = conn["distance"]
            label = f"{conn['source']} - {conn['dest']} ({conn['line']})"
            if not _is_int(d) or d <= 0:
                report.errors.append(f"invalid distance {d!r} for {label}")
                continue
            if d < PLAUSIBLE_MIN_DISTANCE or d > PLAUSIBLE_MAX_DISTANCE:
                report.warnings.append(f"distance {d} m for {label} is outside the plausible range")
            key = (frozenset((conn["source"], conn["dest"])), conn["line"])
            pair_distances.setdefault(key, set()).add(d)
        for (pair, line), values in pair_distances.items():
            if len(values) > 1:
                names = " - ".join(sorted(pair))
                report.warnings.append(
                    f"conflicting distances {sorted(values)} for {names} on line '{line}'"
                )

        return report
