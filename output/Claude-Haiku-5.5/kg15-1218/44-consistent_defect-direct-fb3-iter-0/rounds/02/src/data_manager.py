"""Data integrity checking and data update utilities.

All update functions operate on the raw data dictionary with the structure
``{"stations": [{"name", "lines"}], "connections": [{"source", "dest", "distance", "line"}]}``.
"""

import copy
import json


MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_DISTANCE_M = 100
MAX_DISTANCE_M = 10000


def check_data_integrity(data):
    """Run coverage, connection and distance accuracy checks.

    Args:
        data: Raw subway data dictionary.

    Returns:
        dict: ``{"errors": [str], "warnings": [str]}``.
    """
    errors = []
    warnings = []
    stations = data.get("stations", [])
    connections = data.get("connections", [])

    if not stations:
        errors.append("No stations defined")

    # Station checks.
    names = set()
    station_lines = {}
    for entry in stations:
        name = entry.get("name")
        if not name:
            errors.append(f"Station entry without a name: {entry!r}")
            continue
        if name in names:
            errors.append(f"Duplicate station name: '{name}'")
        names.add(name)
        lines = entry.get("lines")
        if not isinstance(lines, list) or not lines:
            warnings.append(f"Station '{name}' has no line information")
            lines = []
        station_lines.setdefault(name, set()).update(lines)

    # Coverage of main lines.
    known_lines = set()
    for lines in station_lines.values():
        known_lines.update(lines)
    for conn in connections:
        known_lines.add(conn.get("line"))
    lowered = {str(line).lower() for line in known_lines}
    for main_line in MAIN_LINES:
        if main_line.lower() not in lowered:
            warnings.append(f"Main line '{main_line}' is not covered by the network data")

    # Connection integrity and distance accuracy.
    pair_distance = {}
    for index, conn in enumerate(connections):
        src = conn.get("source")
        dst = conn.get("dest")
        line = conn.get("line")
        distance = conn.get("distance")
        label = f"connection #{index} ({src} -> {dst})"
        if src not in names:
            errors.append(f"{label}: source station is not defined")
        if dst not in names:
            errors.append(f"{label}: destination station is not defined")
        if src == dst:
            errors.append(f"{label}: self-loop is not allowed")
        if isinstance(distance, bool) or not isinstance(distance, int):
            errors.append(f"{label}: distance must be an integer in meters")
        elif not MIN_DISTANCE_M <= distance <= MAX_DISTANCE_M:
            warnings.append(f"{label}: distance {distance} m is outside the plausible range "
                            f"{MIN_DISTANCE_M}-{MAX_DISTANCE_M} m")
        if (src, dst) in pair_distance:
            warnings.append(f"{label}: duplicate connection")
        pair_distance[(src, dst)] = distance
        if line not in station_lines.get(src, set()) or line not in station_lines.get(dst, set()):
            warnings.append(f"{label}: line '{line}' is not listed for both endpoints")

    for (src, dst), distance in pair_distance.items():
        reverse = pair_distance.get((dst, src))
        if reverse is None:
            warnings.append(f"Connection {src} -> {dst} has no reverse connection (not bidirectional)")
        elif reverse != distance:
            warnings.append(f"Distance mismatch between {src} -> {dst} ({distance} m) "
                            f"and {dst} -> {src} ({reverse} m)")

    return {"errors": errors, "warnings": warnings}


def format_integrity_report(report):
    """Render an integrity report as text."""
    out = []
    out.append(f"Errors: {len(report['errors'])}")
    for item in report["errors"]:
        out.append(f"  [ERROR] {item}")
    out.append(f"Warnings: {len(report['warnings'])}")
    for item in report["warnings"]:
        out.append(f"  [WARN] {item}")
    if not report["errors"]:
        out.append("Data integrity check passed.")
    return "\n".join(out)


def _find_station(data, name):
    """Return the station entry with the given name, or None."""
    for entry in data.get("stations", []):
        if entry.get("name") == name:
            return entry
    return None


def add_line(data, line_name, station_names, distances):
    """Add a new line with its ordered stations and inter-station distances.

    Missing stations are created. Connections are added in both directions,
    because subway lines run both ways.

    Args:
        data: Raw subway data dictionary (modified in place).
        line_name: Name of the new line.
        station_names: Ordered list of station names on the line.
        distances: Distances in meters between consecutive stations.

    Returns:
        dict: The modified data dictionary.

    Raises:
        ValueError: If the line exists, names are repeated or lengths mismatch.
    """
    existing_lines = {conn.get("line") for conn in data.get("connections", [])}
    for entry in data.get("stations", []):
        existing_lines.update(entry.get("lines", []))
    if line_name in existing_lines:
        raise ValueError(f"Line '{line_name}' already exists")
    if len(station_names) < 2:
        raise ValueError("A line needs at least two stations")
    if len(set(station_names)) != len(station_names):
        raise ValueError("Station names on a line must be unique")
    if len(distances) != len(station_names) - 1:
        raise ValueError("Number of distances must equal number of stations minus one")
    for distance in distances:
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("Distances must be positive integers in meters")

    for name in station_names:
        entry = _find_station(data, name)
        if entry is None:
            data.setdefault("stations", []).append({"name": name, "lines": [line_name]})
        elif line_name not in entry.setdefault("lines", []):
            entry["lines"].append(line_name)

    for i, distance in enumerate(distances):
        a, b = station_names[i], station_names[i + 1]
        data.setdefault("connections", []).append(
            {"source": a, "dest": b, "distance": distance, "line": line_name})
        data["connections"].append(
            {"source": b, "dest": a, "distance": distance, "line": line_name})
    return data


def update_station(data, name, new_name=None, lines=None):
    """Modify a station's name and/or lines.

    Args:
        data: Raw subway data dictionary (modified in place).
        name: Current station name.
        new_name: Optional new station name (renames connections too).
        lines: Optional replacement list of lines.

    Returns:
        dict: The modified data dictionary.

    Raises:
        KeyError: If the station does not exist.
        ValueError: If the new name already exists.
    """
    entry = _find_station(data, name)
    if entry is None:
        raise KeyError(f"Station '{name}' does not exist")
    if lines is not None:
        entry["lines"] = list(lines)
    if new_name and new_name != name:
        if _find_station(data, new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")
        entry["name"] = new_name
        for conn in data.get("connections", []):
            if conn.get("source") == name:
                conn["source"] = new_name
            if conn.get("dest") == name:
                conn["dest"] = new_name
    return data


def update_distance(data, source, dest, distance, bidirectional=True):
    """Update the distance of an existing connection.

    Args:
        data: Raw subway data dictionary (modified in place).
        source: Source station name.
        dest: Destination station name.
        distance: New distance in meters (positive integer).
        bidirectional: If True, also update the reverse connection when present.

    Returns:
        dict: The modified data dictionary.

    Raises:
        ValueError: If the distance is invalid.
        KeyError: If no matching connection exists.
    """
    if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
        raise ValueError("Distance must be a positive integer in meters")
    updated = 0
    for conn in data.get("connections", []):
        if conn.get("source") == source and conn.get("dest") == dest:
            conn["distance"] = distance
            updated += 1
        elif bidirectional and conn.get("source") == dest and conn.get("dest") == source:
            conn["distance"] = distance
            updated += 1
    if updated == 0:
        raise KeyError(f"No connection between '{source}' and '{dest}'")
    return data


def save_data(data, path):
    """Write the raw subway data dictionary to a JSON file (UTF-8)."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def copy_data(data):
    """Return a deep copy of the raw subway data dictionary."""
    return copy.deepcopy(data)
