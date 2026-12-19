"""Subway network management: graph construction, name standardization,
integrity checks, and data update operations.
"""

import json
import re
from collections import deque
from dataclasses import dataclass, field

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

# Main lines that must be present in the dataset.
REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations whose presence indicates adequate coverage.
REPRESENTATIVE_STATIONS = ("Xizhimen", "Dongzhimen", "Tiananmen East", "Zhichunlu")

# Plausible range for inter-station distances in meters (used for accuracy warnings).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


def _normalize_key(name):
    """Normalize a station name for case- and whitespace-insensitive lookup."""
    return re.sub(r"\s+", "", str(name)).lower()


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self):
        """True if no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self):
        """Return a human-readable text report."""
        lines = ["Data integrity check", "-" * 40]
        for key, value in self.stats.items():
            lines.append(f"{key}: {value}")
        lines.append(f"Errors: {len(self.errors)}")
        for item in self.errors:
            lines.append(f"  [ERROR] {item}")
        lines.append(f"Warnings: {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"  [WARN] {item}")
        lines.append("Result: PASS" if self.ok else "Result: FAIL")
        return "\n".join(lines)


class SubwayNetwork:
    """In-memory subway dataset plus the derived weighted graph.

    Attributes:
        data: The raw dataset dict ('stations' and 'connections' lists).
        graph: The Graph built from the dataset.
        build_issues: Problems found while building the graph.
        data_path: Path the dataset was loaded from (used by save()).
    """

    def __init__(self, data=None, data_path=DATA_FILE_PATH):
        self.data_path = data_path
        self.data = data if data is not None else load_subway_data(data_path)
        self.graph = Graph()
        self.build_issues = []
        self._name_index = {}
        self.rebuild()

    # ------------------------------------------------------------- construction
    def rebuild(self):
        """(Re)build the Graph from the raw dataset."""
        graph = Graph()
        issues = []

        for idx, raw in enumerate(self.data["stations"]):
            name = raw.get("name") if isinstance(raw, dict) else None
            if not isinstance(name, str) or not name.strip():
                issues.append(f"Station entry #{idx} has no valid name")
                continue
            if graph.has_station(name):
                issues.append(f"Duplicate station '{name}'")
                continue
            graph.add_station(name, len(graph.station_to_number), raw.get("lines", []))

        seen_edges = set()
        for idx, conn in enumerate(self.data["connections"]):
            if not isinstance(conn, dict):
                issues.append(f"Connection entry #{idx} is malformed")
                continue
            a = conn.get("source")
            b = conn.get("dest")
            line = conn.get("line")
            distance = conn.get("distance")
            na = graph.number_of(a) if isinstance(a, str) else None
            nb = graph.number_of(b) if isinstance(b, str) else None
            if na is None or nb is None:
                issues.append(f"Connection #{idx} references unknown station(s) '{a}' / '{b}'")
                continue
            if na == nb:
                issues.append(f"Connection #{idx} links station '{a}' to itself")
                continue
            if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
                issues.append(f"Connection '{a}'-'{b}' has invalid distance {distance!r}")
                continue
            key = (min(na, nb), max(na, nb), line)
            if key in seen_edges:
                issues.append(f"Duplicate connection '{a}'-'{b}' on line '{line}'")
                continue
            seen_edges.add(key)
            graph.add_edge(Edge(na, nb, distance, line))

        self.graph = graph
        self.build_issues = issues
        self._name_index = {_normalize_key(n): n for n in graph.station_to_number}

    # ----------------------------------------------------------------- queries
    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.graph.station_to_number)

    def line_names(self):
        """Return all line names present in the dataset, sorted."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        for conn in self.data["connections"]:
            if isinstance(conn, dict) and conn.get("line"):
                names.add(conn["line"])
        return sorted(names)

    def standardize_station(self, raw_name):
        """Map a user-entered name to the official station name.

        Matching ignores case and whitespace. Returns None if no station matches.
        """
        if not isinstance(raw_name, str):
            return None
        key = _normalize_key(raw_name)
        if not key:
            return None
        return self._name_index.get(key)

    # ------------------------------------------------------------ data updates
    def _find_station_record(self, name):
        for record in self.data["stations"]:
            if isinstance(record, dict) and record.get("name") == name:
                return record
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line (must be unused).
            station_names: Ordered list of station names (at least two).
                Unknown names create new stations.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: If the input is invalid.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("Station names must not be empty")
        if len(set(names)) != len(names):
            raise ValueError("Station names on a line must be unique")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for d in distances:
            if not isinstance(d, (int, float)) or isinstance(d, bool) or d <= 0:
                raise ValueError(f"Invalid distance {d!r}")

        for name in names:
            record = self._find_station_record(name)
            if record is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in record.get("lines", []):
                record.setdefault("lines", []).append(line_name)

        for i, d in enumerate(distances):
            self.data["connections"].append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": int(d),
                "line": line_name,
            })
        self.rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its list of lines.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        record = self._find_station_record(old_name)
        if record is None:
            raise ValueError(f"Station '{old_name}' does not exist")
        if new_name and new_name != old_name:
            if self._find_station_record(new_name) is not None:
                raise ValueError(f"Station '{new_name}' already exists")
            record["name"] = new_name
            for conn in self.data["connections"]:
                if isinstance(conn, dict):
                    if conn.get("source") == old_name:
                        conn["source"] = new_name
                    if conn.get("dest") == old_name:
                        conn["dest"] = new_name
        if lines is not None:
            record["lines"] = list(dict.fromkeys(lines))
        self.rebuild()

    def update_distance(self, station_a, station_b, distance):
        """Update the distance of every connection between two stations.

        Raises:
            ValueError: If the distance is invalid or no such connection exists.
        """
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise ValueError("Distance must be a positive number of meters")
        matches = [
            c for c in self.data["connections"]
            if isinstance(c, dict) and {c.get("source"), c.get("dest")} == {station_a, station_b}
        ]
        if not matches:
            raise ValueError(f"No connection between '{station_a}' and '{station_b}'")
        for conn in matches:
            conn["distance"] = int(distance)
        self.rebuild()

    def save(self, path=None):
        """Write the current dataset to a JSON file (defaults to the loaded path)."""
        target = path or self.data_path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)

    # --------------------------------------------------------- integrity check
    def check_integrity(self):
        """Run data integrity checks and return an IntegrityReport."""
        report = IntegrityReport()
        report.errors.extend(self.build_issues)
        graph = self.graph

        report.stats = {
            "Stations": graph.station_count,
            "Connections": graph.edge_count,
            "Lines": len(self.line_names()),
        }

        # Coverage of main lines and representative stations.
        known_lines = set(self.line_names())
        for line in REQUIRED_LINES:
            if line not in known_lines:
                report.warnings.append(f"Main line '{line}' is not present in the dataset")
        for station in REPRESENTATIVE_STATIONS:
            if self.standardize_station(station) is None:
                report.warnings.append(f"Representative station '{station}' is missing")

        # Connection consistency: endpoints must exist and list the connection's line.
        for conn in self.data["connections"]:
            if not isinstance(conn, dict):
                continue
            line = conn.get("line")
            for end in (conn.get("source"), conn.get("dest")):
                if not isinstance(end, str) or not graph.has_station(end):
                    continue
                if line not in graph.lines_of(end):
                    report.warnings.append(
                        f"Station '{end}' does not list line '{line}' used by its connection"
                    )

        # Connectivity of the network.
        numbers = list(graph.number_to_station)
        if numbers:
            seen = {numbers[0]}
            queue = deque([numbers[0]])
            while queue:
                node = queue.popleft()
                for edge in graph.neighbors(node):
                    if edge.dest not in seen:
                        seen.add(edge.dest)
                        queue.append(edge.dest)
            unreachable = [graph.name_of(n) for n in numbers if n not in seen]
            if unreachable:
                sample = ", ".join(unreachable[:10])
                report.warnings.append(
                    f"{len(unreachable)} station(s) not connected to the main network: {sample}"
                )

        # Distance accuracy: plausible magnitudes.
        for conn in self.data["connections"]:
            if not isinstance(conn, dict):
                continue
            d = conn.get("distance")
            if isinstance(d, (int, float)) and not isinstance(d, bool):
                if d < MIN_PLAUSIBLE_DISTANCE_M or d > MAX_PLAUSIBLE_DISTANCE_M:
                    report.warnings.append(
                        f"Distance {d} m between '{conn.get('source')}' and "
                        f"'{conn.get('dest')}' is outside the plausible range"
                    )
        return report
