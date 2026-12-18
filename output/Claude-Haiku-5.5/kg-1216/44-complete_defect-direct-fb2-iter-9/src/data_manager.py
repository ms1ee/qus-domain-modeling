"""Data integrity checks and data update helpers for the subway dataset.

All update functions operate on the dataset dictionary in place and return it.
Persist changes with ``data_loader.save_subway_data`` and rebuild the network
with ``network.SubwayNetwork`` afterwards.
"""

import re
from collections import deque

# Representative stations that should appear in the dataset (coverage check).
REPRESENTATIVE_STATIONS = [
    "苹果园", "西单", "天安门东", "西直门", "建国门", "东直门", "国贸",
    "雍和宫", "北京站", "北京西站", "北京南站", "望京", "西二旗", "宋家庄",
]

# Main numbered lines expected in the dataset.
EXPECTED_LINE_NUMBERS = {1, 2, 4, 5, 6, 8, 10, 13, 14, 15}

# Keyword -> human readable name for non-numbered lines.
EXPECTED_LINE_KEYWORDS = {
    "昌平": "Changping Line",
    "亦庄": "Yizhuang Line",
    "房山": "Fangshan Line",
    "机场": "Airport Line",
}

# Plausible range of distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 8000


def _result(errors, warnings):
    return {"ok": not errors, "errors": errors, "warnings": warnings}


def _line_number(line):
    """Extract the numeric part of a line name such as '1号线' or 'Line 1'."""
    match = re.search(r"(\d+)\s*号线", line) or re.search(r"Line\s*(\d+)", line, re.IGNORECASE)
    return int(match.group(1)) if match else None


def check_data_integrity(data):
    """Run integrity checks on the subway dataset.

    Checks performed:
        * structure and duplicate station names,
        * station coverage (representative stations and main lines),
        * connection integrity (endpoints exist, lines match stations),
        * distance accuracy (positive integers in a plausible range),
        * network connectivity.

    Returns:
        dict: ``{"ok": bool, "errors": [str], "warnings": [str]}``.
    """
    errors = []
    warnings = []

    if not isinstance(data, dict):
        errors.append("dataset root must be a JSON object")
        return _result(errors, warnings)

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        errors.append("'stations' must be a list")
        stations = []
    if not isinstance(connections, list):
        errors.append("'connections' must be a list")
        connections = []

    names = set()
    station_lines = {}
    for index, station in enumerate(stations):
        if not isinstance(station, dict):
            errors.append(f"station #{index} is not an object")
            continue
        name = station.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"station #{index} has no valid name")
            continue
        if name in names:
            errors.append(f"duplicate station name '{name}'")
        names.add(name)
        lines = station.get("lines")
        if not isinstance(lines, list) or not lines:
            errors.append(f"station '{name}' has no lines")
            lines = []
        station_lines[name] = {line for line in lines if isinstance(line, str)}

    # Coverage of representative stations.
    for representative in REPRESENTATIVE_STATIONS:
        if representative not in names:
            warnings.append(f"representative station '{representative}' is missing")

    # Coverage of main lines.
    all_lines = set().union(*station_lines.values()) if station_lines else set()
    found_numbers = {n for n in (_line_number(line) for line in all_lines) if n is not None}
    for number in sorted(EXPECTED_LINE_NUMBERS - found_numbers):
        warnings.append(f"expected line {number}号线 has no stations in the dataset")
    for keyword, label in EXPECTED_LINE_KEYWORDS.items():
        if not any(keyword in line for line in all_lines):
            warnings.append(f"expected {label} has no stations in the dataset")

    # Connection integrity and distance accuracy.
    seen = set()
    adjacency = {name: set() for name in names}
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            errors.append(f"connection #{index} is not an object")
            continue
        src = conn.get("source")
        dst = conn.get("dest")
        distance = conn.get("distance")
        line = conn.get("line")
        label = f"connection #{index} ({src} - {dst})"

        endpoints_ok = True
        for role, endpoint in (("source", src), ("dest", dst)):
            if not isinstance(endpoint, str):
                errors.append(f"{label}: {role} must be a station name")
                endpoints_ok = False
            elif endpoint not in names:
                errors.append(f"{label}: {role} station '{endpoint}' is not in the station list")
                endpoints_ok = False

        if endpoints_ok and src == dst:
            errors.append(f"{label}: source and destination are the same station")

        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            errors.append(f"{label}: distance must be a positive integer (meters)")
        elif distance < MIN_PLAUSIBLE_DISTANCE or distance > MAX_PLAUSIBLE_DISTANCE:
            warnings.append(f"{label}: distance {distance} m is outside the plausible range")

        if not isinstance(line, str) or not line.strip():
            errors.append(f"{label}: line name is missing")
        elif endpoints_ok:
            for endpoint in (src, dst):
                if line not in station_lines.get(endpoint, set()):
                    warnings.append(f"{label}: line '{line}' is not listed for station '{endpoint}'")

        if endpoints_ok and isinstance(line, str):
            key = (frozenset((src, dst)), line)
            if key in seen:
                warnings.append(f"{label}: duplicate connection on line '{line}'")
            seen.add(key)
            adjacency[src].add(dst)
            adjacency[dst].add(src)

    # Connectivity of the network.
    if names:
        start = min(names)
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in adjacency[current]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        unreachable = sorted(names - visited)
        if unreachable:
            sample = ", ".join(unreachable[:5])
            warnings.append(
                f"{len(unreachable)} station(s) are not connected to the network: {sample}"
            )

    return _result(errors, warnings)


def format_integrity_report(result):
    """Render the result of ``check_data_integrity`` as text."""
    lines = []
    lines.append("Data integrity check: " + ("PASSED" if result["ok"] else "FAILED"))
    lines.append(f"Errors: {len(result['errors'])}")
    for message in result["errors"]:
        lines.append(f"  [ERROR] {message}")
    lines.append(f"Warnings: {len(result['warnings'])}")
    for message in result["warnings"]:
        lines.append(f"  [WARN] {message}")
    return "\n".join(lines)


def add_line(data, line_name, station_names, distances):
    """Add a new line to the dataset.

    Args:
        data: The dataset dictionary (modified in place).
        line_name: Name of the new line.
        station_names: Ordered list of station names on the line.
        distances: Distances in meters between consecutive stations.

    Returns:
        dict: The updated dataset.

    Raises:
        ValueError: If the input is inconsistent or the line already exists.
    """
    line_name = str(line_name).strip() if line_name is not None else ""
    if not line_name:
        raise ValueError("line name must not be empty")
    station_names = [str(name).strip() for name in station_names]
    if len(station_names) < 2:
        raise ValueError("a line needs at least two stations")
    if any(not name for name in station_names):
        raise ValueError("station names must not be empty")
    if len(distances) != len(station_names) - 1:
        raise ValueError("number of distances must be one less than number of stations")
    for distance in distances:
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distances must be positive integers (meters)")

    stations = data.setdefault("stations", [])
    connections = data.setdefault("connections", [])
    for station in stations:
        if line_name in station.get("lines", []):
            raise ValueError(f"line '{line_name}' already exists")
    for conn in connections:
        if conn.get("line") == line_name:
            raise ValueError(f"line '{line_name}' already exists")

    index = {station["name"]: station for station in stations}
    for name in station_names:
        if name in index:
            station = index[name]
            station.setdefault("lines", [])
            if line_name not in station["lines"]:
                station["lines"].append(line_name)
        else:
            station = {"name": name, "lines": [line_name]}
            stations.append(station)
            index[name] = station

    for i, distance in enumerate(distances):
        connections.append({
            "source": station_names[i],
            "dest": station_names[i + 1],
            "distance": distance,
            "line": line_name,
        })
    return data


def modify_station(data, old_name, new_name=None, lines=None):
    """Modify a station's name and/or lines.

    Renaming also updates every connection that references the station.

    Returns:
        dict: The updated dataset.

    Raises:
        KeyError: If the station does not exist.
        ValueError: If the new name is already used.
    """
    stations = data.get("stations", [])
    station = next((s for s in stations if s.get("name") == old_name), None)
    if station is None:
        raise KeyError(f"station '{old_name}' does not exist")

    if new_name is not None and new_name != old_name:
        new_name = str(new_name).strip()
        if not new_name:
            raise ValueError("new station name must not be empty")
        if any(s.get("name") == new_name for s in stations):
            raise ValueError(f"station '{new_name}' already exists")
        station["name"] = new_name
        for conn in data.get("connections", []):
            if conn.get("source") == old_name:
                conn["source"] = new_name
            if conn.get("dest") == old_name:
                conn["dest"] = new_name

    if lines is not None:
        unique_lines = []
        for line in lines:
            line = str(line).strip()
            if line and line not in unique_lines:
                unique_lines.append(line)
        station["lines"] = unique_lines
    return data


def update_distance(data, source, dest, distance, line=None):
    """Update the distance of an existing connection (both directions).

    Args:
        data: The dataset dictionary (modified in place).
        source: One endpoint station name.
        dest: The other endpoint station name.
        distance: New distance in meters (positive integer).
        line: Optionally restrict the update to connections on this line.

    Returns:
        dict: The updated dataset.

    Raises:
        KeyError: If no matching connection exists.
        ValueError: If the distance is invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
        raise ValueError("distance must be a positive integer (meters)")
    updated = 0
    for conn in data.get("connections", []):
        same_pair = {conn.get("source"), conn.get("dest")} == {source, dest}
        if same_pair and (line is None or conn.get("line") == line):
            conn["distance"] = distance
            updated += 1
    if updated == 0:
        raise KeyError(f"no connection between '{source}' and '{dest}'")
    return data
