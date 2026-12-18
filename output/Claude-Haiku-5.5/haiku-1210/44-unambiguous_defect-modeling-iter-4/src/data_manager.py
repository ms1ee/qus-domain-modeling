"""Data integrity checks and data update operations on the subway dataset.

All update functions operate on the raw data dictionary (as loaded from
``subway_data.json``) and return it; persist the result with
``data_loader.save_subway_data`` and rebuild the network if needed.
"""

from __future__ import annotations

from collections import deque

from models import SubwayError

ERROR = "ERROR"
WARNING = "WARNING"

# Lines whose presence is expected in a complete Beijing Subway dataset.
REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
# Plausible bounds for a single inter-station distance (meters).
MIN_PLAUSIBLE_DISTANCE = 50
MAX_PLAUSIBLE_DISTANCE = 5000


def check_integrity(data: dict) -> list[tuple[str, str]]:
    """Run integrity checks and return a list of ``(severity, message)``.

    Checks performed:
      * station data: duplicate names, missing lines;
      * connection data: references to unknown stations, self-loops,
        malformed or non-positive distances, lines not served by endpoints,
        duplicate connections;
      * coverage: required main lines present in the dataset;
      * connectivity: every station reachable from every other station;
      * distance accuracy: distances outside a plausible range.
    """
    issues: list[tuple[str, str]] = []

    def add(severity: str, message: str) -> None:
        issues.append((severity, message))

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        add(ERROR, "data must contain 'stations' and 'connections' lists")
        return issues

    station_lines: dict[str, set] = {}
    for entry in stations:
        name = entry.get("name") if isinstance(entry, dict) else None
        if not name:
            add(ERROR, f"station entry without a name: {entry!r}")
            continue
        if name in station_lines:
            add(ERROR, f"duplicate station name '{name}'")
            continue
        lines = entry.get("lines", []) if isinstance(entry, dict) else []
        if not lines:
            add(WARNING, f"station '{name}' has no line information")
        station_lines[name] = set(lines)

    conn_lines: set = set()
    seen_pairs: set = set()
    adjacency: dict[str, set] = {name: set() for name in station_lines}

    for index, conn in enumerate(connections):
        tag = f"connection #{index}"
        if not isinstance(conn, dict):
            add(ERROR, f"{tag} is not an object")
            continue
        missing = [key for key in ("source", "dest", "distance", "line")
                   if key not in conn]
        if missing:
            add(ERROR, f"{tag} is missing fields: {', '.join(missing)}")
            continue
        src, dst, dist, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
        conn_lines.add(line)
        unknown = [name for name in (src, dst) if name not in station_lines]
        for name in unknown:
            add(ERROR, f"{tag} references unknown station '{name}'")
        if src == dst:
            add(ERROR, f"{tag} is a self-loop at '{src}'")
            continue
        if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist <= 0:
            add(ERROR, f"{tag} ({src} - {dst}) has invalid distance {dist!r}")
            continue
        if dist < MIN_PLAUSIBLE_DISTANCE or dist > MAX_PLAUSIBLE_DISTANCE:
            add(WARNING, f"{tag} ({src} - {dst}) distance {dist} m is outside "
                         f"the plausible range {MIN_PLAUSIBLE_DISTANCE}-"
                         f"{MAX_PLAUSIBLE_DISTANCE} m")
        for name in (src, dst):
            if name in station_lines and line not in station_lines[name]:
                add(WARNING, f"{tag}: station '{name}' is not listed on line '{line}'")
        key = (frozenset((src, dst)), line)
        if key in seen_pairs:
            add(WARNING, f"duplicate connection {src} - {dst} on line '{line}'")
        seen_pairs.add(key)
        if src in adjacency and dst in adjacency:
            adjacency[src].add(dst)
            adjacency[dst].add(src)

    all_lines = {line.casefold() for line in conn_lines}
    for lines in station_lines.values():
        all_lines.update(line.casefold() for line in lines)
    for required in REQUIRED_LINES:
        if required.casefold() not in all_lines:
            add(WARNING, f"required main line '{required}' is not covered by the data")

    if station_lines:
        start = next(iter(station_lines))
        reached = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in adjacency.get(current, ()):
                if nxt not in reached:
                    reached.add(nxt)
                    queue.append(nxt)
        unreachable = sorted(set(station_lines) - reached)
        for name in unreachable:
            add(ERROR, f"station '{name}' is disconnected from the network")

    return issues


def run_data_check(data: dict) -> tuple[bool, list[str]]:
    """Run :func:`check_integrity` and format a printable report.

    Returns:
        ``(passed, lines)`` where ``passed`` is False if any ERROR was found.
    """
    issues = check_integrity(data)
    lines = [f"[{severity}] {message}" for severity, message in issues]
    errors = sum(1 for severity, _ in issues if severity == ERROR)
    warnings = len(issues) - errors
    station_count = len(data.get("stations", [])) if isinstance(data.get("stations"), list) else 0
    conn_count = len(data.get("connections", [])) if isinstance(data.get("connections"), list) else 0
    lines.append(f"Checked {station_count} stations and {conn_count} connections: "
                 f"{errors} error(s), {warnings} warning(s).")
    passed = errors == 0
    lines.append("Data check PASSED." if passed else "Data check FAILED.")
    return passed, lines


def _line_exists(data: dict, line_name: str) -> bool:
    folded = line_name.casefold()
    for entry in data.get("stations", []):
        if any(str(line).casefold() == folded for line in entry.get("lines", [])):
            return True
    for conn in data.get("connections", []):
        if str(conn.get("line", "")).casefold() == folded:
            return True
    return False


def add_line(data: dict, line_name: str, station_names: list[str],
             distances: list[int]) -> dict:
    """Add a new line with an ordered station sequence and segment distances.

    Stations not yet in the dataset are created; existing stations gain the
    new line in their line list (making them interchanges where applicable).

    Raises:
        SubwayError: on invalid or conflicting input.
    """
    if not line_name or not line_name.strip():
        raise SubwayError("line name must not be empty")
    line_name = line_name.strip()
    if _line_exists(data, line_name):
        raise SubwayError(f"line '{line_name}' already exists")
    if len(station_names) < 2:
        raise SubwayError("a line needs at least two stations")
    if len(set(station_names)) != len(station_names):
        raise SubwayError("station sequence contains duplicates")
    if len(distances) != len(station_names) - 1:
        raise SubwayError("number of distances must be stations - 1")
    for dist in distances:
        if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
            raise SubwayError(f"distance {dist!r} must be a positive integer (meters)")

    by_name = {entry["name"]: entry for entry in data["stations"]}
    for name in station_names:
        if name in by_name:
            if line_name not in by_name[name].setdefault("lines", []):
                by_name[name]["lines"].append(line_name)
        else:
            entry = {"name": name, "lines": [line_name]}
            data["stations"].append(entry)
            by_name[name] = entry

    for index, dist in enumerate(distances):
        data["connections"].append({
            "source": station_names[index],
            "dest": station_names[index + 1],
            "distance": dist,
            "line": line_name,
        })
    return data


def update_station(data: dict, name: str, new_name: str | None = None,
                   lines: list[str] | None = None) -> dict:
    """Rename a station and/or replace its line list.

    Renaming also updates every connection referencing the station.

    Raises:
        SubwayError: if the station is unknown or the new name is taken.
    """
    entry = next((s for s in data["stations"] if s.get("name") == name), None)
    if entry is None:
        raise SubwayError(f"unknown station '{name}'")
    if new_name and new_name != name:
        if any(s.get("name") == new_name for s in data["stations"]):
            raise SubwayError(f"station '{new_name}' already exists")
        entry["name"] = new_name
        for conn in data["connections"]:
            if conn.get("source") == name:
                conn["source"] = new_name
            if conn.get("dest") == name:
                conn["dest"] = new_name
    if lines is not None:
        entry["lines"] = list(dict.fromkeys(lines))
    return data


def update_distance(data: dict, station_a: str, station_b: str, distance: int,
                    line: str | None = None) -> int:
    """Update the distance of every connection between two adjacent stations.

    Returns:
        The number of connections updated.

    Raises:
        SubwayError: for invalid distances or if no such connection exists.
    """
    if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
        raise SubwayError("distance must be a positive integer (meters)")
    updated = 0
    for conn in data["connections"]:
        pair = {conn.get("source"), conn.get("dest")}
        if pair != {station_a, station_b}:
            continue
        if line is not None and conn.get("line") != line:
            continue
        conn["distance"] = distance
        updated += 1
    if updated == 0:
        raise SubwayError(f"no connection between '{station_a}' and '{station_b}'")
    return updated
