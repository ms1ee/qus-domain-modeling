"""Subway network model: builds the graph from the dataset and manages its data.

Station names are mapped to integer numbers here; the ``Graph`` only stores numbers.
Every connection in the dataset is a bidirectional link (trains run both ways), so it
is added to the graph once and the graph stores both traversal directions.
"""

import difflib
import re
from dataclasses import dataclass, field

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Lines that must be present in the dataset.
MAIN_LINES = (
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

# One representative station per main line, used for data coverage checks.
REPRESENTATIVE_STATIONS = (
    ("Line 1", "Pingguoyuan"),
    ("Line 2", "Xizhimen"),
    ("Line 4", "Beijing Zoo"),
    ("Line 5", "Songjiazhuang"),
    ("Line 6", "Haidian Wuluju"),
    ("Line 8", "Zhushikou"),
    ("Line 10", "Liangmaqiao"),
    ("Line 13", "Lishuiqiao"),
    ("Line 14", "Beijing South"),
    ("Line 15", "Wangjing West"),
    ("Changping Line", "Changping Xishankou"),
    ("Yizhuang Line", "Yizhuang Railway Station"),
    ("Fangshan Line", "Yancun Dong"),
    ("Airport Line", "T3 Terminal"),
)

MIN_REASONABLE_DISTANCE_M = 50
MAX_REASONABLE_DISTANCE_M = 10000

_NORMALIZE_RE = re.compile(r"[\s\-_'\u2019\u00b7.]")
_DIGITS_RE = re.compile(r"\d+")


def _clean(text):
    """Collapse internal whitespace and strip the ends of a string."""
    return " ".join(str(text).split())


def _normalize(name):
    """Normalise a station name for lenient matching (case, spaces, punctuation, '站')."""
    key = _NORMALIZE_RE.sub("", _clean(name).lower())
    if key.endswith("站"):
        key = key[:-1]
    return key


def _line_sort_key(line):
    """Sort lines numerically where possible (Line 2 before Line 10)."""
    match = _DIGITS_RE.search(line)
    if match:
        return (0, int(match.group()), line)
    return (1, 0, line)


def _validate_distance(distance):
    """Return the distance as an int, or raise ValueError if it is not a positive number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise ValueError(f"distance must be a positive number of meters, got {distance!r}")
    return int(round(distance))


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        """True when no errors were found (warnings do not fail the check)."""
        return not self.errors

    def format(self):
        """Return a human-readable multi-line description of the report."""
        lines = ["Data integrity check: " + ("PASSED" if self.ok else "FAILED")]
        if self.errors:
            lines.append(f"Errors ({len(self.errors)}):")
            lines.extend(f"  [ERROR] {msg}" for msg in self.errors)
        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            lines.extend(f"  [WARN] {msg}" for msg in self.warnings)
        if not self.errors and not self.warnings:
            lines.append("No issues found.")
        return "\n".join(lines)


class SubwayNetwork:
    """The Beijing Subway network: station mapping, graph and data-management API.

    Args:
        data: optional pre-loaded dataset dictionary.
        data_path: optional path of the dataset file (used when ``data`` is None).
    """

    def __init__(self, data=None, data_path=None):
        if data is None:
            data = load_subway_data(data_path if data_path is not None else DATA_FILE_PATH)
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self._next_number = 0
        self._explicit = {}          # (source name, dest name) -> distance from the dataset
        self._build_errors = []
        self._build_warnings = []
        self._norm_map = {}
        self._norm_list = []
        self._build(data)
        self._rebuild_index()

    # ----- construction ------------------------------------------------------
    def _build(self, data):
        stations = data.get("stations", []) or []
        connections = data.get("connections", []) or []

        for idx, entry in enumerate(stations):
            name = entry.get("name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not _clean(name):
                self._build_errors.append(f"station entry #{idx} has no valid name")
                continue
            name = _clean(name)
            self._ensure_station(name)
            raw_lines = entry.get("lines", []) or []
            self._add_lines(name, raw_lines)

        valid = []
        seen = set()
        for idx, conn in enumerate(connections):
            try:
                src = _clean(conn["source"])
                dst = _clean(conn["dest"])
                line = _clean(conn["line"])
                distance = conn["distance"]
            except (KeyError, TypeError, AttributeError):
                self._build_errors.append(f"connection #{idx} is malformed")
                continue
            if not src or not dst or not line:
                self._build_errors.append(f"connection #{idx} has empty fields")
                continue
            if src == dst:
                self._build_errors.append(f"connection #{idx} is a self-loop at '{src}'")
                continue
            try:
                distance = _validate_distance(distance)
            except ValueError as exc:
                self._build_errors.append(f"connection #{idx} ({src} -> {dst}): {exc}")
                continue
            key = (src, dst, line)
            if key in seen:
                self._build_warnings.append(f"duplicate connection {src} -> {dst} on {line} ignored")
                continue
            seen.add(key)
            if (src, dst) in self._explicit and self._explicit[(src, dst)] != distance:
                self._build_warnings.append(f"conflicting distances listed for {src} -> {dst}")
            self._explicit.setdefault((src, dst), distance)
            valid.append((src, dst, distance, line))

        added = set()
        for src, dst, distance, line in valid:
            self._ensure_station(src)
            self._ensure_station(dst)
            self._ensure_line_listed(src, line)
            self._ensure_line_listed(dst, line)
            # A link listed in both directions is stored only once.
            pair = (min(src, dst), max(src, dst), line)
            if pair in added:
                continue
            added.add(pair)
            src_no = self.station_to_number[src]
            dst_no = self.station_to_number[dst]
            self.graph.add_edge(Edge(src_no, dst_no, distance, line))

        reported = set()
        for (src, dst), distance in self._explicit.items():
            other = self._explicit.get((dst, src))
            if other is not None and other != distance and (dst, src) not in reported:
                reported.add((src, dst))
                self._build_warnings.append(
                    f"asymmetric distances between {src} and {dst}: {distance} m vs {other} m"
                )

    def _ensure_station(self, name):
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number)
            self.graph.station_lines.setdefault(name, [])
        return self.station_to_number[name]

    def _add_lines(self, name, lines):
        current = list(self.graph.station_lines.get(name, []))
        for line in lines:
            text = _clean(line)
            if text and text not in current:
                current.append(text)
        self.graph.set_station_lines(name, current)

    def _ensure_line_listed(self, name, line):
        current = self.graph.station_lines.get(name, [])
        if line not in current:
            if current:
                self._build_warnings.append(
                    f"station '{name}' is used on {line} but not listed with that line; added it"
                )
            self._add_lines(name, [line])

    def _rebuild_index(self):
        self._norm_map = {}
        self._norm_list = []
        for name in self.station_to_number:
            key = _normalize(name)
            if key not in self._norm_map:
                self._norm_map[key] = name
            self._norm_list.append((key, name))

    # ----- lookups -----------------------------------------------------------
    def station_names(self):
        """Return all station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def get_number(self, name):
        """Return the station number for an official station name (KeyError if unknown)."""
        return self.station_to_number[name]

    def station_name(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def lines_of(self, name):
        """Return the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self):
        """Return all line names, sorted numerically where possible."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines, key=_line_sort_key)

    def stations_on_line(self, line):
        """Return the names of all stations served by ``line``."""
        return [name for name in self.station_names() if line in self.lines_of(name)]

    def transfer_stations(self):
        """Return ``(name, lines)`` for every station served by two or more lines."""
        result = []
        for name in self.station_names():
            lines = self.lines_of(name)
            if len(lines) >= 2:
                result.append((name, lines))
        return result

    def standardize_name(self, raw_name):
        """Map a user-entered name to the official station name.

        Returns the official name, or None if no official station matches leniently
        (case, spaces, hyphens and a trailing '站' are ignored).
        """
        cleaned = _clean(raw_name)
        if cleaned in self.station_to_number:
            return cleaned
        key = _normalize(cleaned)
        if not key:
            return None
        return self._norm_map.get(key)

    def find_nearest_station(self, raw_name):
        """Return ``(official name, similarity score in [0, 1])`` of the closest station.

        Returns ``(None, 0.0)`` if the network is empty.
        """
        key = _normalize(raw_name)
        best_name, best_score = None, 0.0
        for norm, official in self._norm_list:
            score = difflib.SequenceMatcher(None, key, norm).ratio()
            if score > best_score:
                best_name, best_score = official, score
        return best_name, best_score

    # ----- data management ---------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new subway line.

        Args:
            line_name: name of the new line (must not already exist).
            station_names: ordered list of station names on the line. Unknown stations
                are created.
            distances: distances in meters between consecutive stations
                (``len(station_names) - 1`` values).

        Raises:
            ValueError: on invalid or conflicting input.
        """
        line = _clean(line_name)
        if not line:
            raise ValueError("line name must not be empty")
        if line in self.all_lines():
            raise ValueError(f"line '{line}' already exists")
        names = [_clean(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line must not list the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("distances must contain one value per consecutive station pair")
        valid_distances = [_validate_distance(d) for d in distances]

        for name in names:
            self._ensure_station(name)
            self._add_lines(name, [line])
        for idx, distance in enumerate(valid_distances):
            a = self.station_to_number[names[idx]]
            b = self.station_to_number[names[idx + 1]]
            self.graph.add_edge(Edge(a, b, distance, line))
        self._rebuild_index()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Returns:
            the official name of the station after modification.

        Raises:
            ValueError: if the station is unknown or the new name is already taken.
        """
        old = _clean(old_name)
        if old not in self.station_to_number:
            raise ValueError(f"station '{old}' does not exist")
        number = self.station_to_number[old]
        official = old
        if new_name is not None:
            new = _clean(new_name)
            if not new:
                raise ValueError("new station name must not be empty")
            if new != old:
                if new in self.station_to_number:
                    raise ValueError(f"station '{new}' already exists")
                del self.station_to_number[old]
                self.station_to_number[new] = number
                self.number_to_station[number] = new
                self.graph.station_lines[new] = self.graph.station_lines.pop(old, [])
                official = new
        if lines is not None:
            cleaned = [_clean(line) for line in lines if _clean(line)]
            self.graph.set_station_lines(official, cleaned)
        self._rebuild_index()
        return official

    def update_distance(self, source_name, dest_name, distance, line=None):
        """Update the distance of the connection between two adjacent stations.

        Both traversal directions stored in the graph are updated.

        Args:
            source_name, dest_name: official station names.
            distance: new distance in meters (positive).
            line: optional line name to restrict the update to.

        Returns:
            number of connections updated.

        Raises:
            ValueError: if the stations are unknown, the distance is invalid, or no
                connection exists between them.
        """
        new_distance = _validate_distance(distance)
        if source_name not in self.station_to_number or dest_name not in self.station_to_number:
            raise ValueError("both stations must exist to update a distance")
        a = self.station_to_number[source_name]
        b = self.station_to_number[dest_name]
        forward = self.graph.edges_between(a, b)
        backward = self.graph.edges_between(b, a)
        if line is not None:
            forward = [e for e in forward if e.line == line]
            backward = [e for e in backward if e.line == line]
        if not forward and not backward:
            raise ValueError(f"no connection between '{source_name}' and '{dest_name}'")
        for edge in forward + backward:
            edge.distance = new_distance
        return max(len(forward), len(backward))

    # ----- integrity ---------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks and return an ``IntegrityReport``.

        Checks performed:
            * coverage of main lines and representative stations;
            * isolated stations and connectivity of the network;
            * plausibility of distances and symmetry of listed connections;
            * issues recorded while loading the dataset.
        """
        report = IntegrityReport()
        report.errors.extend(self._build_errors)
        report.warnings.extend(self._build_warnings)

        present_lines = set(self.all_lines())
        for line in MAIN_LINES:
            if line not in present_lines:
                report.errors.append(f"main line '{line}' has no stations in the dataset")

        for line, station in REPRESENTATIVE_STATIONS:
            if station not in self.station_to_number:
                report.warnings.append(f"representative station '{station}' of {line} is missing")
            elif line not in self.lines_of(station):
                report.warnings.append(f"representative station '{station}' is not listed on {line}")

        has_links = set()
        neighbors = {v: set() for v in self.graph.vertices()}
        for edge in self.graph.edges():
            has_links.add(edge.source)
            has_links.add(edge.dest)
            neighbors[edge.source].add(edge.dest)
            neighbors[edge.dest].add(edge.source)
            if not (MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M):
                report.warnings.append(
                    f"distance {edge.distance} m on {edge.line} between "
                    f"'{self.number_to_station[edge.source]}' and "
                    f"'{self.number_to_station[edge.dest]}' is outside the plausible range"
                )

        for name, number in self.station_to_number.items():
            if number not in has_links:
                report.errors.append(f"station '{name}' is isolated (no connections)")
            if not self.lines_of(name):
                report.warnings.append(f"station '{name}' is not assigned to any line")

        visited = set()
        component_sizes = []
        for vertex in self.graph.vertices():
            if vertex in visited:
                continue
            size = 0
            stack = [vertex]
            visited.add(vertex)
            while stack:
                current = stack.pop()
                size += 1
                for nxt in neighbors.get(current, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
            component_sizes.append(size)
        if len(component_sizes) > 1:
            report.warnings.append(
                f"network has {len(component_sizes)} disconnected components "
                f"(sizes: {sorted(component_sizes, reverse=True)})"
            )
        return report
