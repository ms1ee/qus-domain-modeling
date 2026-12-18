"""Subway data management: integrity checks and data updates."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from data_loader import DATA_FILE_PATH, load_subway_data
from subway_network import SubwayNetwork

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations used to verify station coverage of main lines.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Sihui East", "Tiananmen West"),
    "Line 2": ("Xizhimen", "Dongzhimen", "Jianguomen"),
    "Line 4": ("Beijing Zoo", "Xizhimen", "Gaojiaoqiao"),
}

MIN_SEGMENT_METERS = 50
MAX_SEGMENT_METERS = 10000


class DataUpdateError(Exception):
    """Raised when a requested data update is invalid."""


@dataclass
class IntegrityReport:
    """Result of a data integrity check."""
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    info: list = field(default_factory=list)

    @property
    def is_ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self):
        """Render the report as human-readable text."""
        lines = ["Data integrity check", "=" * 40]
        lines.append(f"Errors: {len(self.errors)}")
        lines.extend(f"  [ERROR] {item}" for item in self.errors)
        lines.append(f"Warnings: {len(self.warnings)}")
        lines.extend(f"  [WARN] {item}" for item in self.warnings)
        lines.extend(f"  [INFO] {item}" for item in self.info)
        lines.append("Result: " + ("PASSED" if self.is_ok else "FAILED"))
        return "\n".join(lines)


class DataManager:
    """Owns the raw subway dataset and the network built from it.

    Attributes:
        data_source: path of the file the data was loaded from.
        data: raw dataset dict (stations and connections).
        network: SubwayNetwork built from the current data.
        last_loaded: timestamp of the last (re)build.
    """

    def __init__(self, data_source=DATA_FILE_PATH, data=None):
        self.data_source = data_source
        self.data = data if data is not None else load_subway_data(data_source)
        self.last_loaded = datetime.now()
        self.network = SubwayNetwork(self.data)

    def _rebuild(self):
        """Rebuild the network graph after a data change."""
        self.network = SubwayNetwork(self.data)
        self.last_loaded = datetime.now()

    def _all_lines(self):
        lines = {c["line"] for c in self.data["connections"]}
        for station in self.data["stations"]:
            lines.update(station.get("lines", []))
        return lines

    # ----- integrity ---------------------------------------------------------

    def check_integrity(self):
        """Run coverage, connection and distance checks on the dataset.

        Returns:
            IntegrityReport
        """
        report = IntegrityReport()
        stations = self.data["stations"]
        connections = self.data["connections"]

        station_names = [s["name"] for s in stations]
        station_set = set(station_names)
        station_lines = defaultdict(set)
        for station in stations:
            station_lines[station["name"]].update(station.get("lines", []))

        # Station data
        for name, count in Counter(station_names).items():
            if count > 1:
                report.errors.append(f"Duplicate station entry: '{name}'")
        for station in stations:
            if not station.get("lines"):
                report.warnings.append(f"Station '{station['name']}' has no line information")

        referenced = {c["source"] for c in connections} | {c["dest"] for c in connections}
        for name in sorted(referenced - station_set):
            report.warnings.append(
                f"Station '{name}' appears in connections but not in the station list"
            )

        # Coverage of main lines
        all_lines = set().union(*station_lines.values()) if station_lines else set()
        all_lines |= {c["line"] for c in connections}
        for line in MAIN_LINES:
            if line not in all_lines:
                report.errors.append(f"Main line missing from data: '{line}'")
        for line, representatives in REPRESENTATIVE_STATIONS.items():
            if line in all_lines and not any(r in station_set for r in representatives):
                report.warnings.append(
                    f"No representative station of '{line}' found in station list"
                )

        # Connection integrity and distance accuracy
        adjacency = defaultdict(set)
        for name in station_set | referenced:
            adjacency[name]
        listed = set()
        touched = set()
        for conn in connections:
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            dist = conn.get("distance")
            label = f"{src} -> {dst} ({line})"

            if src == dst:
                report.errors.append(f"Connection starts and ends at the same station: {label}")
            if not isinstance(dist, int) or isinstance(dist, bool) or dist <= 0:
                report.errors.append(f"Invalid distance for {label}: {dist!r}")
            elif not MIN_SEGMENT_METERS <= dist <= MAX_SEGMENT_METERS:
                report.warnings.append(
                    f"Suspicious distance for {label}: {dist} m "
                    f"(expected {MIN_SEGMENT_METERS}-{MAX_SEGMENT_METERS} m)"
                )

            key = (src, dst, line)
            if key in listed:
                report.warnings.append(f"Duplicate connection: {label}")
            listed.add(key)

            for name in (src, dst):
                if line not in station_lines.get(name, set()):
                    report.warnings.append(
                        f"Station '{name}' is used by {line} but does not list that line"
                    )
                touched.add((name, line))

            adjacency[src].add(dst)
            adjacency[dst].add(src)

        for src, dst, line in listed:
            if (dst, src, line) not in listed:
                report.info.append(
                    f"Only one direction listed for {src} -> {dst} ({line}); "
                    f"reverse direction is added automatically"
                )

        # Station-line consistency and connectivity
        for station in stations:
            for line in station.get("lines", []):
                if (station["name"], line) not in touched:
                    report.warnings.append(
                        f"Station '{station['name']}' lists {line} but has no connection on it"
                    )
        for name in station_names:
            if not adjacency.get(name):
                report.warnings.append(f"Station '{name}' is isolated (no connections)")

        seen = set()
        components = 0
        for start in adjacency:
            if start in seen:
                continue
            components += 1
            stack = [start]
            seen.add(start)
            while stack:
                node = stack.pop()
                for neighbour in adjacency[node]:
                    if neighbour not in seen:
                        seen.add(neighbour)
                        stack.append(neighbour)
        if components > 1:
            report.warnings.append(f"Network has {components} disconnected components")

        report.info.append(
            f"{len(station_set)} stations, {len(connections)} connections, {len(all_lines)} lines"
        )
        return report

    # ----- updates -----------------------------------------------------------

    def add_line(self, line_name, station_names, distances):
        """Add a new line from an ordered station list and segment distances.

        Args:
            line_name: name of the new line.
            station_names: ordered list of station names (at least two).
            distances: list of segment distances in meters (len = stations - 1).

        Raises:
            DataUpdateError: if the input is invalid.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise DataUpdateError("Line name cannot be empty")
        if line_name in self._all_lines():
            raise DataUpdateError(f"Line '{line_name}' already exists")

        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise DataUpdateError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise DataUpdateError("Station list of a line cannot contain duplicates")
        if len(distances) != len(names) - 1:
            raise DataUpdateError("Number of distances must be one less than number of stations")
        try:
            dists = [int(d) for d in distances]
        except (TypeError, ValueError) as exc:
            raise DataUpdateError("Distances must be integers in meters") from exc
        if any(d <= 0 for d in dists):
            raise DataUpdateError("Distances must be positive")

        by_name = {s["name"]: s for s in self.data["stations"]}
        for name in names:
            if name in by_name:
                station = by_name[name]
                station.setdefault("lines", [])
                if line_name not in station["lines"]:
                    station["lines"].append(line_name)
            else:
                station = {"name": name, "lines": [line_name]}
                self.data["stations"].append(station)
                by_name[name] = station

        for index in range(len(names) - 1):
            self.data["connections"].append({
                "source": names[index],
                "dest": names[index + 1],
                "distance": dists[index],
                "line": line_name,
            })
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            DataUpdateError: if the station is unknown or the new name is taken.
        """
        entry = next((s for s in self.data["stations"] if s["name"] == old_name), None)
        if entry is None:
            raise DataUpdateError(f"Station '{old_name}' does not exist")

        if new_name and new_name != old_name:
            new_name = new_name.strip()
            if any(s["name"] == new_name for s in self.data["stations"]):
                raise DataUpdateError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name

        if lines is not None:
            entry["lines"] = list(lines)
        self._rebuild()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Raises:
            DataUpdateError: if no matching connection exists or distance is invalid.
        """
        try:
            value = int(distance)
        except (TypeError, ValueError) as exc:
            raise DataUpdateError("Distance must be an integer in meters") from exc
        if value <= 0:
            raise DataUpdateError("Distance must be positive")

        matched = [
            c for c in self.data["connections"]
            if {c["source"], c["dest"]} == {source, dest}
            and (line is None or c["line"] == line)
        ]
        if not matched:
            raise DataUpdateError(f"No connection between '{source}' and '{dest}'")
        for conn in matched:
            conn["distance"] = value
        self._rebuild()

    def save(self, path=None):
        """Write the current dataset to a JSON file (default: the loaded file)."""
        target = path or self.data_source
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=2)
