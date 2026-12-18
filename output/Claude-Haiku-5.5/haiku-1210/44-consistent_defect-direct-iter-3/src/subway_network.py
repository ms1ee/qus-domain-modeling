"""Subway network data management.

Holds stations, lines and connections loaded from subway_data.json, keeps
the station-number mapping and the Graph in sync, resolves user-entered
station names, supports data updates and runs integrity checks.
"""
import difflib
import re
from dataclasses import dataclass, field

from data_loader import DATA_FILE_PATH, load_subway_data, DataLoadError  # noqa: F401
from models import Edge, Graph, line_key


# Representative main lines that must be covered by the dataset (PRD 4.1).
EXPECTED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Keywords used to recognise named (non-numbered) lines in the data.
NAMED_LINE_KEYWORDS = {
    "Changping Line": ("changping", "昌平"),
    "Yizhuang Line": ("yizhuang", "亦庄"),
    "Fangshan Line": ("fangshan", "房山"),
    "Airport Line": ("airport", "机场"),
}

LONG_DISTANCE_WARNING_M = 5000
SHORT_DISTANCE_WARNING_M = 100
REPORT_EXAMPLE_LIMIT = 5


def normalize_station_name(name):
    """Normalise a station name for lenient matching (case, spaces, '站')."""
    text = re.sub(r"\s+", "", str(name)).lower()
    for suffix in ("station", "站"):
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
    return text


def _expected_line_present(expected, actual_lines):
    """Return True if an expected main line is represented in actual_lines."""
    if expected in NAMED_LINE_KEYWORDS:
        compact = [re.sub(r"\s+", "", line).lower() for line in actual_lines]
        keywords = NAMED_LINE_KEYWORDS[expected]
        return any(keyword in text for text in compact for keyword in keywords)
    number = re.search(r"\d+", expected).group(0)
    return ("line" + number) in {line_key(line) for line in actual_lines}


@dataclass
class IntegrityReport:
    """Result of the data integrity check."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    info: list = field(default_factory=list)

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self):
        """Return a human readable multi-line report."""
        lines = ["Data integrity check", "===================="]
        lines.extend(f"[info]    {item}" for item in self.info)
        lines.extend(f"[warning] {item}" for item in self.warnings)
        lines.extend(f"[error]   {item}" for item in self.errors)
        status = "PASSED" if self.ok else "FAILED"
        lines.append(f"Result: {status} ({len(self.errors)} error(s), {len(self.warnings)} warning(s))")
        return "\n".join(lines)


class SubwayNetwork:
    """In-memory subway network model with station numbering and a Graph."""

    def __init__(self, data=None, path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(path)
        self.stations = {}          # station name -> list of line names
        self.connections = []       # dicts: source, dest, distance, line
        self._implicit_stations = set()
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()
        self._norm_index = {}
        self._load(data)
        self.rebuild()

    # ----- loading and building -------------------------------------------
    def _load(self, data):
        """Populate stations and connections from the raw dataset."""
        for item in data.get("stations", []):
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            lines = [str(line).strip() for line in item.get("lines", []) if str(line).strip()]
            existing = self.stations.setdefault(name, [])
            for line in lines:
                if line not in existing:
                    existing.append(line)

        for item in data.get("connections", []):
            source = str(item.get("source", "")).strip()
            dest = str(item.get("dest", "")).strip()
            line = str(item.get("line", "")).strip()
            try:
                distance = int(item.get("distance"))
            except (TypeError, ValueError):
                distance = -1  # flagged as invalid by check_integrity
            for name in (source, dest):
                if name and name not in self.stations:
                    self.stations[name] = []
                    self._implicit_stations.add(name)
                if name and line and line not in self.stations[name]:
                    self.stations[name].append(line)
            self.connections.append({
                "source": source,
                "dest": dest,
                "distance": distance,
                "line": line,
            })

    def rebuild(self):
        """Recreate station numbers, the Graph and the name index."""
        self.station_to_number = {}
        self.number_to_station = []
        graph = Graph()
        for name, lines in self.stations.items():
            number = len(self.number_to_station)
            self.number_to_station.append(name)
            self.station_to_number[name] = number
            graph.register_station(number, name)
            graph.set_station_lines(name, lines)

        for conn in self.connections:
            if conn["distance"] < 0:
                continue  # invalid distances are excluded from routing
            graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))
        self.graph = graph

        self._norm_index = {}
        for name in self.stations:
            self._norm_index.setdefault(normalize_station_name(name), name)

    # ----- queries --------------------------------------------------------
    def station_names(self):
        return list(self.stations.keys())

    def all_lines(self):
        """Return all distinct line names in order of first appearance."""
        result = []
        for lines in self.stations.values():
            for line in lines:
                if line not in result:
                    result.append(line)
        return result

    def lines_of(self, name):
        """Return the lines serving a station (exact name required)."""
        return list(self._require_station(name) and self.stations[name.strip()])

    def resolve_station(self, name):
        """Map user input to an official station name.

        Exact matches are returned as-is; otherwise normalised matching is
        tried, and finally the nearest station (by string similarity) is used.
        """
        text = (name or "").strip()
        if not text:
            raise ValueError("Station name must not be empty.")
        if not self.stations:
            raise ValueError("The subway network has no stations.")
        if text in self.stations:
            return text
        key = normalize_station_name(text)
        if key in self._norm_index:
            return self._norm_index[key]
        matches = difflib.get_close_matches(key, list(self._norm_index.keys()), n=1, cutoff=0.0)
        return self._norm_index[matches[0]]

    def _require_station(self, name):
        text = (name or "").strip()
        if text not in self.stations:
            raise ValueError(f"Station '{text}' does not exist.")
        return text

    # ----- data updates ---------------------------------------------------
    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line with its ordered stations and consecutive distances (meters)."""
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty.")
        if line_key(line_name) in {line_key(line) for line in self.all_lines()}:
            raise ValueError(f"Line '{line_name}' already exists.")
        names = [str(name).strip() for name in station_names]
        if len(names) < 2 or any(not name for name in names):
            raise ValueError("A line needs at least two named stations.")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than number of stations.")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                raise ValueError("Distances must be positive integers (meters).")

        for name in names:
            lines = self.stations.setdefault(name, [])
            if line_name not in lines:
                lines.append(line_name)

        for index, distance in enumerate(distances):
            source, dest = names[index], names[index + 1]
            self.connections.append({"source": source, "dest": dest,
                                     "distance": distance, "line": line_name})
            if bidirectional:
                self.connections.append({"source": dest, "dest": source,
                                         "distance": distance, "line": line_name})
        self.rebuild()

    def modify_station(self, name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its line membership."""
        old = self._require_station(name)
        lines = list(self.stations[old])
        for line in add_lines:
            if line and line not in lines:
                lines.append(line)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)

        final = old
        if new_name is not None and new_name.strip():
            final = new_name.strip()
            if final != old and final in self.stations:
                raise ValueError(f"Station '{final}' already exists.")

        updated = {}
        for key, value in self.stations.items():
            if key == old:
                updated[final] = lines
            else:
                updated[key] = value
        self.stations = updated

        if final != old:
            for conn in self.connections:
                if conn["source"] == old:
                    conn["source"] = final
                if conn["dest"] == old:
                    conn["dest"] = final
            if old in self._implicit_stations:
                self._implicit_stations.discard(old)
                self._implicit_stations.add(final)
        self.rebuild()

    def update_distance(self, source, dest, distance, bidirectional=True):
        """Update the distance (meters) of an existing connection."""
        src = self._require_station(source)
        dst = self._require_station(dest)
        if isinstance(distance, bool) or not isinstance(distance, int) or distance < 0:
            raise ValueError("Distance must be a non-negative integer (meters).")
        changed = 0
        for conn in self.connections:
            forward = conn["source"] == src and conn["dest"] == dst
            backward = bidirectional and conn["source"] == dst and conn["dest"] == src
            if forward or backward:
                conn["distance"] = distance
                changed += 1
        if changed == 0:
            raise ValueError(f"No connection between '{src}' and '{dst}'.")
        self.rebuild()
        return changed

    # ----- integrity check ------------------------------------------------
    def check_integrity(self):
        """Run coverage, connection and distance checks; return an IntegrityReport."""
        report = IntegrityReport()
        report.info.append(f"Stations: {len(self.stations)}")
        report.info.append(f"Connections: {len(self.connections)}")
        report.info.append(f"Lines: {len(self.all_lines())}")

        # Station data coverage of main lines
        lines = self.all_lines()
        for expected in EXPECTED_MAIN_LINES:
            if not _expected_line_present(expected, lines):
                report.warnings.append(f"Main line not covered by dataset: {expected}")

        # Station-level checks
        for name, station_lines in self.stations.items():
            if not station_lines:
                report.warnings.append(f"Station '{name}' has no line assigned.")
        for name in sorted(self._implicit_stations):
            report.warnings.append(f"Station '{name}' is referenced by connections but not listed in stations.")

        # Connection and distance checks
        valid_keys = set()
        for index, conn in enumerate(self.connections):
            label = f"{conn['source']} -> {conn['dest']} ({conn['line']})"
            if conn["source"] not in self.stations or conn["dest"] not in self.stations:
                report.errors.append(f"Connection {label} references an unknown station.")
            if not conn["line"]:
                report.errors.append(f"Connection {label} has no line name.")
            if conn["distance"] <= 0:
                report.errors.append(f"Connection {label} has invalid distance {conn['distance']}.")
            elif conn["distance"] > LONG_DISTANCE_WARNING_M:
                report.warnings.append(f"Connection {label} has unusually long distance {conn['distance']} m.")
            elif conn["distance"] < SHORT_DISTANCE_WARNING_M:
                report.warnings.append(f"Connection {label} has unusually short distance {conn['distance']} m.")
            key = (conn["source"], conn["dest"], conn["line"])
            if key in valid_keys:
                report.warnings.append(f"Duplicate connection {label}.")
            valid_keys.add(key)

        missing_reverse = []
        for conn in self.connections:
            if (conn["dest"], conn["source"], conn["line"]) not in valid_keys:
                missing_reverse.append(f"{conn['source']} -> {conn['dest']} ({conn['line']})")
        if missing_reverse:
            report.warnings.append(
                f"{len(missing_reverse)} connection(s) have no reverse direction; "
                f"e.g. {', '.join(missing_reverse[:REPORT_EXAMPLE_LIMIT])}"
            )

        # Isolated stations (no connection at all)
        connected = set()
        for conn in self.connections:
            connected.add(conn["source"])
            connected.add(conn["dest"])
        isolated = [name for name in self.stations if name not in connected]
        for name in isolated[:REPORT_EXAMPLE_LIMIT]:
            report.warnings.append(f"Station '{name}' is not connected to any other station.")
        if len(isolated) > REPORT_EXAMPLE_LIMIT:
            report.warnings.append(f"{len(isolated)} stations are not connected in total.")

        return report
