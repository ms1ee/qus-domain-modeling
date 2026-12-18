"""Data integrity checks and data update operations for the subway dataset.

All functions work on the raw dataset dictionary returned by
data_loader.load_subway_data, so they can be used before the network model
is built.
"""

from dataclasses import dataclass, field


REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations whose absence is reported as a warning.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Tiananmen East"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
    "Line 13": ("Huilongguan",),
}

MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 5000


class DataUpdateError(Exception):
    """Raised when a requested data update is invalid."""


@dataclass
class IntegrityReport:
    """Result of the data integrity check."""
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def is_ok(self):
        return not self.errors

    def format(self):
        lines = ["Data integrity check"]
        if not self.errors and not self.warnings:
            lines.append("  All checks passed.")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARNING] {message}")
        lines.append("Result: " + ("OK" if self.is_ok else f"FAILED ({len(self.errors)} error(s))"))
        return "\n".join(lines)


def _components(pairs):
    """Count connected components of an undirected graph given as pairs."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        root_a, root_b = find(a), find(b)
        if root_a != root_b:
            parent[root_a] = root_b
    return len({find(x) for x in list(parent)})


def check_station_coverage(data, report):
    """Verify main lines and representative stations are present."""
    names = set()
    lines = set()
    for station in data.get("stations", []):
        if not isinstance(station, dict) or not station.get("name"):
            report.errors.append(f"malformed station entry: {station!r}")
            continue
        names.add(station["name"])
        lines.update(station.get("lines", []))
    for conn in data.get("connections", []):
        if isinstance(conn, dict):
            lines.add(conn.get("line"))

    if not names:
        report.errors.append("dataset contains no stations")
    for line in REQUIRED_MAIN_LINES:
        if line not in lines:
            report.errors.append(f"main line '{line}' has no stations in the dataset")
    for line, representatives in REPRESENTATIVE_STATIONS.items():
        for station in representatives:
            if station not in names:
                report.warnings.append(f"representative station '{station}' of {line} is missing")


def check_connections(data, report):
    """Check referential integrity and connectivity of the connections."""
    names = set()
    station_lines = {}
    for station in data.get("stations", []):
        if isinstance(station, dict) and station.get("name"):
            names.add(station["name"])
            station_lines[station["name"]] = set(station.get("lines", []))

    seen = set()
    line_pairs = {}
    connected_names = set()
    for index, conn in enumerate(data.get("connections", [])):
        if not isinstance(conn, dict):
            report.errors.append(f"connection #{index} is malformed")
            continue
        src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
        label = f"connection #{index} ({src} - {dst}, {line})"
        if not line:
            report.errors.append(f"{label}: missing line name")
            continue
        for endpoint in (src, dst):
            if endpoint not in names:
                report.errors.append(f"{label}: station '{endpoint}' is not in the station list")
        if src == dst:
            report.errors.append(f"{label}: connects a station to itself")
            continue
        for endpoint in (src, dst):
            if endpoint in station_lines and line not in station_lines[endpoint]:
                report.warnings.append(f"{label}: station '{endpoint}' is not listed as on {line}")
        key = (line, frozenset((src, dst)))
        if key in seen:
            report.warnings.append(f"{label}: duplicate connection")
        seen.add(key)
        line_pairs.setdefault(line, []).append((src, dst))
        connected_names.add(src)
        connected_names.add(dst)

    for line, pairs in sorted(line_pairs.items()):
        if _components(pairs) > 1:
            report.warnings.append(f"line '{line}' is not a single connected chain of stations")

    isolated = sorted(names - connected_names)
    if isolated:
        report.warnings.append("stations without any connection: " + ", ".join(isolated))


def check_distances(data, report):
    """Verify that distances are positive integers within plausible bounds."""
    for index, conn in enumerate(data.get("connections", [])):
        if not isinstance(conn, dict):
            continue
        distance = conn.get("distance")
        label = f"connection #{index} ({conn.get('source')} - {conn.get('dest')})"
        if isinstance(distance, bool) or not isinstance(distance, int):
            report.errors.append(f"{label}: distance must be an integer number of meters")
        elif distance <= 0:
            report.errors.append(f"{label}: distance must be positive")
        elif not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(f"{label}: distance {distance} m is outside the plausible range")


def run_integrity_check(data):
    """Run all integrity checks and return an IntegrityReport."""
    report = IntegrityReport()
    check_station_coverage(data, report)
    check_connections(data, report)
    check_distances(data, report)
    return report


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
        raise DataUpdateError("distance must be a positive integer number of meters")


def add_line(data, line_name, station_names, distances):
    """Add a new line with its ordered station sequence and segment distances.

    Args:
        data: raw dataset dictionary (modified in place).
        line_name: name of the new line.
        station_names: ordered list of station names on the line.
        distances: list of distances (meters) between consecutive stations.

    Returns:
        The modified dataset.
    """
    line_name = " ".join(str(line_name).split())
    if not line_name:
        raise DataUpdateError("line name must not be empty")
    existing_lines = set()
    for station in data["stations"]:
        existing_lines.update(station.get("lines", []))
    for conn in data["connections"]:
        existing_lines.add(conn.get("line"))
    if line_name in existing_lines:
        raise DataUpdateError(f"line '{line_name}' already exists")
    if len(station_names) < 2:
        raise DataUpdateError("a line needs at least two stations")
    if len(set(station_names)) != len(station_names):
        raise DataUpdateError("station names on a line must be unique")
    if len(distances) != len(station_names) - 1:
        raise DataUpdateError("number of distances must equal number of stations minus one")
    for distance in distances:
        _validate_distance(distance)

    by_name = {station["name"]: station for station in data["stations"]}
    for name in station_names:
        if name in by_name:
            if line_name not in by_name[name].setdefault("lines", []):
                by_name[name]["lines"].append(line_name)
        else:
            new_station = {"name": name, "lines": [line_name]}
            data["stations"].append(new_station)
            by_name[name] = new_station

    for index, distance in enumerate(distances):
        data["connections"].append({
            "source": station_names[index],
            "dest": station_names[index + 1],
            "distance": distance,
            "line": line_name,
        })
    return data


def update_station(data, name, new_name=None, lines=None):
    """Modify a station's name and/or line list.

    Renaming also updates every connection that refers to the station.

    Returns:
        The modified dataset.
    """
    station = None
    for entry in data["stations"]:
        if entry.get("name") == name:
            station = entry
            break
    if station is None:
        raise DataUpdateError(f"station '{name}' does not exist")

    if new_name is not None and new_name != name:
        new_name = " ".join(str(new_name).split())
        if not new_name:
            raise DataUpdateError("new station name must not be empty")
        if any(entry.get("name") == new_name for entry in data["stations"]):
            raise DataUpdateError(f"station '{new_name}' already exists")
        station["name"] = new_name
        for conn in data["connections"]:
            if conn.get("source") == name:
                conn["source"] = new_name
            if conn.get("dest") == name:
                conn["dest"] = new_name

    if lines is not None:
        cleaned = []
        for line in lines:
            line = str(line).strip()
            if line and line not in cleaned:
                cleaned.append(line)
        if not cleaned:
            raise DataUpdateError("a station must belong to at least one line")
        station["lines"] = cleaned
    return data


def update_distance(data, source, dest, distance, line=None):
    """Update the distance between two adjacent stations.

    Args:
        line: optionally restrict the update to connections on this line.

    Returns:
        Number of connections updated.
    """
    _validate_distance(distance)
    matched = 0
    for conn in data["connections"]:
        same_pair = {conn.get("source"), conn.get("dest")} == {source, dest}
        if same_pair and (line is None or conn.get("line") == line):
            conn["distance"] = distance
            matched += 1
    if matched == 0:
        raise DataUpdateError(f"no connection found between '{source}' and '{dest}'")
    return matched
