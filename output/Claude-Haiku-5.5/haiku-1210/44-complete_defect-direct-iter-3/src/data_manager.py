"""
Data management for the Beijing Subway network dataset.

Provides:
  - check_integrity: coverage, connection and distance checks (--check_data).
  - add_line, modify_station, update_distance: data update mechanisms.

All update functions operate on the in-memory dataset dictionary and
validate their inputs; persist changes with data_loader.save_subway_data.
"""

from collections import defaultdict

# Representative stations of main lines that must be present in the dataset.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan", "Sihui East", "Wangfujing"],
    "Line 2": ["Xizhimen", "Jianguomen", "Chegongzhuang"],
    "Line 4": ["Beijing Zoo"],
    "Line 5": ["Songjiazhuang", "Dongdan"],
}

# Plausible distance range (meters) for adjacent stations.
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


class IntegrityReport:
    """Collects errors and warnings from an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self):
        lines = []
        if not self.errors and not self.warnings:
            lines.append("Data integrity check passed: no issues found.")
        for err in self.errors:
            lines.append(f"[ERROR] {err}")
        for warn in self.warnings:
            lines.append(f"[WARNING] {warn}")
        lines.append(f"Summary: {len(self.errors)} error(s), {len(self.warnings)} warning(s)")
        lines.append("Result: " + ("PASSED" if self.ok else "FAILED"))
        return "\n".join(lines)


def check_integrity(data):
    """
    Run data integrity checks on the dataset.

    Checks performed:
      - coverage of representative stations of main lines
      - connection integrity (known stations, known lines, no duplicates)
      - distance accuracy (positive integers within a plausible range)
      - per-line connectivity and isolated stations

    Returns:
        IntegrityReport
    """
    report = IntegrityReport()
    if not isinstance(data, dict):
        report.errors.append("dataset must be a JSON object")
        return report
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        report.errors.append("dataset must contain 'stations' and 'connections' arrays")
        return report

    station_lines = {}
    for idx, station in enumerate(stations):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str) \
                or not station["name"].strip():
            report.errors.append(f"station #{idx} has no valid name")
            continue
        name = station["name"]
        if name in station_lines:
            report.errors.append(f"duplicate station name '{name}'")
        lines = station.get("lines")
        if not isinstance(lines, list) or not lines:
            report.errors.append(f"station '{name}' has no lines")
            lines = []
        station_lines[name] = lines

    _check_coverage(station_lines, report)
    _check_connections(connections, station_lines, report)
    _check_line_connectivity(connections, station_lines, report)
    return report


def _check_coverage(station_lines, report):
    """Verify representative stations of main lines are present."""
    for line, names in REPRESENTATIVE_STATIONS.items():
        for name in names:
            if name not in station_lines:
                report.errors.append(f"representative station '{name}' of {line} is missing")
            elif line not in station_lines[name]:
                report.errors.append(f"station '{name}' is not listed on {line}")


def _check_connections(connections, station_lines, report):
    """Verify connection records reference known stations, lines and sane distances."""
    seen = set()
    for idx, conn in enumerate(connections):
        label = f"connection #{idx}"
        if not isinstance(conn, dict):
            report.errors.append(f"{label} is not an object")
            continue
        missing = [k for k in ("source", "dest", "distance", "line") if k not in conn]
        if missing:
            report.errors.append(f"{label} is missing fields: {', '.join(missing)}")
            continue
        src, dst = conn["source"], conn["dest"]
        dist, line = conn["distance"], conn["line"]

        for endpoint in (src, dst):
            if endpoint not in station_lines:
                report.errors.append(f"{label}: station '{endpoint}' is not defined in stations")
        if src == dst:
            report.errors.append(f"{label}: station '{src}' connects to itself")

        if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
            report.errors.append(f"{label}: distance must be a positive integer in meters")
        elif not MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(
                f"{label}: distance {dist} m between '{src}' and '{dst}' is outside the "
                f"plausible range {MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m"
            )

        for endpoint in (src, dst):
            if endpoint in station_lines and line not in station_lines[endpoint]:
                report.errors.append(
                    f"{label}: station '{endpoint}' is not listed on line '{line}'"
                )

        key = (frozenset((src, dst)), line)
        if key in seen:
            report.errors.append(f"{label}: duplicate connection '{src}' - '{dst}' on '{line}'")
        seen.add(key)


def _check_line_connectivity(connections, station_lines, report):
    """Warn about lines split into several components and isolated stations."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    line_stations = defaultdict(set)
    connected = set()
    for conn in connections:
        if not isinstance(conn, dict) or "source" not in conn or "dest" not in conn:
            continue
        src, dst, line = conn["source"], conn["dest"], conn.get("line")
        line_stations[line].update((src, dst))
        connected.update((src, dst))
        parent[find(src)] = find(dst)

    for line, names in line_stations.items():
        roots = {find(n) for n in names}
        if len(roots) > 1:
            report.warnings.append(f"line '{line}' is split into {len(roots)} disconnected segments")

    for name, lines in station_lines.items():
        if name not in connected:
            report.warnings.append(f"station '{name}' has no connections")


def add_line(data, line_name, station_names, distances):
    """
    Add a new line with its ordered stations and inter-station distances.

    Stations that already exist are reused (becoming transfer stations if they
    gain a new line); new stations are created.

    Args:
        data: Dataset dictionary (modified in place).
        line_name: Name of the new line.
        station_names: Ordered list of station names along the line.
        distances: Distances in meters between consecutive stations.

    Returns:
        dict: The modified dataset.

    Raises:
        ValueError: On invalid or conflicting input.
    """
    if not isinstance(line_name, str) or not line_name.strip():
        raise ValueError("line name must be a non-empty string")
    line_name = line_name.strip()
    if len(station_names) < 2:
        raise ValueError("a line needs at least two stations")
    if len(distances) != len(station_names) - 1:
        raise ValueError("distances must have one entry per consecutive station pair")
    if len(set(station_names)) != len(station_names):
        raise ValueError("station names on a line must be unique")
    for dist in distances:
        if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
            raise ValueError("distances must be positive integers in meters")
    if any(conn.get("line") == line_name for conn in data["connections"]):
        raise ValueError(f"line '{line_name}' already has connections")
    if any(line_name in st.get("lines", []) for st in data["stations"]):
        raise ValueError(f"line '{line_name}' already exists")

    for name in station_names:
        station = _find_station(data, name)
        if station is None:
            data["stations"].append({"name": name, "lines": [line_name]})
        elif line_name not in station["lines"]:
            station["lines"].append(line_name)

    for a, b, dist in zip(station_names, station_names[1:], distances):
        data["connections"].append({"source": a, "dest": b, "distance": int(dist), "line": line_name})
    return data


def modify_station(data, old_name, new_name=None, lines=None):
    """
    Rename a station and/or replace its list of lines.

    Args:
        data: Dataset dictionary (modified in place).
        old_name: Current station name.
        new_name: New station name (optional).
        lines: New list of line names (optional).

    Returns:
        dict: The updated station record.

    Raises:
        KeyError: If the station does not exist.
        ValueError: On conflicting names or lines that break existing connections.
    """
    station = _find_station(data, old_name)
    if station is None:
        raise KeyError(f"station '{old_name}' does not exist")

    final_name = old_name
    if new_name is not None and new_name != old_name:
        if not new_name.strip():
            raise ValueError("new station name must be non-empty")
        if _find_station(data, new_name) is not None:
            raise ValueError(f"station '{new_name}' already exists")
        final_name = new_name

    final_lines = list(station["lines"]) if lines is None else list(lines)
    if lines is not None and not final_lines:
        raise ValueError("a station must belong to at least one line")

    for conn in data["connections"]:
        if conn["source"] == old_name:
            conn["source"] = final_name
        if conn["dest"] == old_name:
            conn["dest"] = final_name
        if final_name in (conn["source"], conn["dest"]) and conn["line"] not in final_lines:
            raise ValueError(
                f"line '{conn['line']}' has a connection at '{final_name}' but is not in the new lines"
            )

    station["name"] = final_name
    station["lines"] = final_lines
    return station


def update_distance(data, source, dest, distance):
    """
    Update the distance between two directly connected stations.

    Args:
        data: Dataset dictionary (modified in place).
        source: One endpoint station name.
        dest: The other endpoint station name.
        distance: New distance in meters (positive integer).

    Returns:
        list: The connection records that were updated.

    Raises:
        KeyError: If the stations are not directly connected.
        ValueError: If the distance is invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
        raise ValueError("distance must be a positive integer in meters")
    updated = []
    for conn in data["connections"]:
        if {conn["source"], conn["dest"]} == {source, dest}:
            conn["distance"] = distance
            updated.append(conn)
    if not updated:
        raise KeyError(f"no connection between '{source}' and '{dest}'")
    return updated


def _find_station(data, name):
    """Return the station record with the given name, or None."""
    for station in data["stations"]:
        if station["name"] == name:
            return station
    return None
